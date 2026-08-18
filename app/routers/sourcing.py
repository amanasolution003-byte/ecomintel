from fastapi import APIRouter, Depends, HTTPException, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
import json
import os
import uuid
import urllib.parse
from datetime import datetime

from ..database import get_db, BASE_DIR
from ..models import Product, ProductIdea, PLATFORMS
from ..services import scraper1688, multiscraper
from ..services.sourcing import (
    compute_winning_score, to_usd, parse_tiers, serialize_tiers, estimate_selling_price,
    FX_RATES,
)
from ..services.excel_export import export_product_ideas

router = APIRouter()
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "app", "templates"))

FX_CONV = FX_RATES


@router.get("/sourcing", response_class=HTMLResponse)
def sourcing_home(request: Request, db: Session = Depends(get_db)):
    # Dernières recherches (batchs) et dernières pistes
    ideas = db.query(ProductIdea).order_by(ProductIdea.created_at.desc()).limit(100).all()
    batches = {}
    for i in ideas:
        batches.setdefault(i.batch_id, []).append(i)
    msg = request.query_params.get("msg")
    return templates.TemplateResponse(
        "sourcing.html",
        {
            "request": request,
            "batches": batches,
            "platforms": PLATFORMS,
            "ideas": ideas,
            "msg": msg,
            "sources": [
                {"id": "1688", "name": "1688 (国内)"},
                {"id": "alibaba", "name": "Alibaba"},
                {"id": "made_in_china", "name": "Made-in-China"},
                {"id": "dhgate", "name": "DHgate"},
            ],
        },
    )


@router.post("/sourcing/auth")
def sourcing_auth(source: str = Form("1688"), db: Session = Depends(get_db)):
    """Ouvre le navigateur pour passer le captcha / login de la source (60s)."""
    try:
        page = scraper1688.browser()
        page.get(multiscraper.auth_url(source))
    except Exception as e:
        raise HTTPException(503, f"Impossible d'ouvrir le navigateur : {e}")
    time.sleep(60)
    return RedirectResponse(url="/sourcing", status_code=303)


@router.post("/sourcing/search")
def sourcing_search(
    keyword: str = Form(...),
    source: str = Form("1688"),
    platform: str = Form("amazon"),
    location_filter: str = Form(""),
    only_factory: bool = Form(False),
    max_results: int = Form(20),
    db: Session = Depends(get_db),
):
    try:
        result = multiscraper.search(
            source=source,
            keyword=keyword,
            page_num=1,
            max_results=max_results,
            location_filter=location_filter,
            only_factory=only_factory,
        )
    except RuntimeError as e:
        raise HTTPException(503, f"Scraping ne peut pas lancer le navigateur sur cet environnement : {e}")
    except Exception as e:
        raise HTTPException(503, f"Scraping indisponible sur cet environnement : {e}")

    if "error" in result:
        if result["error"] == "AUTH_REQUIRED":
            raise HTTPException(502, "La plateforme demande une vérification (captcha / login). Ouvrez le navigateur sur votre PC pour passer la sécurité, puis réessayez.")
        raise HTTPException(502, result["error"])

    currency = multiscraper.get_source_info(source)["currency"]
    items = result.get("items", [])
    if not items:
        return RedirectResponse(
            url=f"/sourcing?msg=0&src={source}&kw={urllib.parse.quote(keyword)}",
            status_code=303,
        )

    batch_id = uuid.uuid4().hex[:12]
    for item in items:
        db.add(ProductIdea(
            batch_id=batch_id,
            source=source,
            title=item.get("title") or "Sans titre",
            source_url=item.get("url"),
            keyword=keyword,
            image_url=item.get("image_url"),
            source_price=item.get("source_price"),
            currency=currency,
            supplier_name=item.get("company"),
            is_factory=item.get("is_factory", False),
            platform_target=platform,
            selling_price=estimate_selling_price(item.get("source_price"), currency, platform),
            status="new",
        ))
    db.commit()
    return RedirectResponse(url=f"/sourcing/batch/{batch_id}", status_code=303)


@router.get("/sourcing/batch/{batch_id}", response_class=HTMLResponse)
def sourcing_batch(batch_id: str, request: Request, db: Session = Depends(get_db)):
    ideas = db.query(ProductIdea).filter(ProductIdea.batch_id == batch_id).all()
    if not ideas:
        raise HTTPException(404, "Batch introuvable")

    enriched = []
    for i in ideas:
        enriched.append({
            "idea": i,
            "price_usd": to_usd(i.source_price, i.currency),
        })
    # Tri par prix croissant (comparateur fournisseurs)
    enriched.sort(key=lambda x: x["price_usd"])
    return templates.TemplateResponse(
        "sourcing_results.html",
        {"request": request, "batch_id": batch_id, "keyword": ideas[0].keyword, "items": enriched},
    )


@router.get("/sourcing/batch/{batch_id}/export")
def export_batch_xlsx(batch_id: str, db: Session = Depends(get_db)):
    ideas = db.query(ProductIdea).filter(ProductIdea.batch_id == batch_id).all()
    if not ideas:
        raise HTTPException(404, "Batch introuvable")
    buf = export_product_ideas(ideas, include_analysis=False)
    filename = f"ecomintel_sourcing_{batch_id}_{datetime.now().strftime('%Y%m%d')}.xlsx"
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/sourcing/export/all")
def export_all_ideas_xlsx(db: Session = Depends(get_db)):
    ideas = db.query(ProductIdea).all()
    buf = export_product_ideas(ideas, include_analysis=True)
    filename = f"ecomintel_sourcing_all_{datetime.now().strftime('%Y%m%d')}.xlsx"
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/sourcing/import_url")
def sourcing_import_url(
    url: str = Form(...),
    source: str = Form("1688"),
    platform: str = Form("amazon"),
    db: Session = Depends(get_db),
):
    try:
        detail = multiscraper.get_detail(source, url)
    except Exception as e:
        raise HTTPException(503, f"Scraping indisponible sur cet environnement : {e}")
    if "error" in detail:
        if detail["error"] == "AUTH_REQUIRED":
            raise HTTPException(502, "La plateforme demande une vérification (captcha / login).")
        raise HTTPException(502, detail["error"])

    currency = multiscraper.get_source_info(source)["currency"]
    tiers = detail.get("tiers", [])
    min_price = tiers[0]["price"] if tiers else None

    idea = ProductIdea(
        batch_id=uuid.uuid4().hex[:12],
        source=source,
        title=detail.get("title") or "Produit importé",
        source_url=url,
        source_price=min_price,
        moq=tiers[0]["qty"] if tiers else None,
        currency=currency,
        price_tiers=serialize_tiers(tiers),
        platform_target=platform,
        selling_price=estimate_selling_price(min_price, currency, platform),
        status="new",
    )
    idea.data = json.dumps({
        "logistics": detail.get("logistics", ""),
        "attrs": detail.get("attrs", {}),
    }, ensure_ascii=False)
    db.add(idea)
    db.commit()
    db.refresh(idea)
    return RedirectResponse(url=f"/sourcing/{idea.id}", status_code=303)


@router.post("/sourcing/{idea_id}/chat")
def sourcing_chat(idea_id: int, db: Session = Depends(get_db)):
    """Ouvre le chat avec le fournisseur dans le navigateur local (PC uniquement)."""
    idea = db.get(ProductIdea, idea_id)
    if not idea:
        raise HTTPException(404, "Piste introuvable")

    try:
        page = multiscraper.open_chat(idea.source, idea.source_url)
    except Exception as e:
        raise HTTPException(503, f"Impossible d'ouvrir le chat (navigateur indisponible ?) : {e}")

    return HTMLResponse(
        f'<html><body><p>Chat ouvert. <a href="/sourcing/{idea_id}">Retour à la piste</a></p>'
        f'<script>window.location.href="/sourcing/{idea_id}";</script></body></html>'
    )


@router.get("/sourcing/{idea_id}", response_class=HTMLResponse)
def sourcing_detail(idea_id: int, request: Request, db: Session = Depends(get_db)):
    idea = db.get(ProductIdea, idea_id)
    if not idea:
        raise HTTPException(404, "Piste introuvable")

    tiers = parse_tiers(idea.price_tiers)
    supplier = _supplier_dict(idea)

    # Prix d'achat selon le volume envisagé
    price_at_qty = scraper1688.price_at_qty(tiers, idea.qty_assumed or 100) if tiers else None
    base_price = price_at_qty or idea.source_price

    analysis = compute_winning_score(
        source_price=base_price,
        currency=idea.currency,
        shipping_usd=idea.shipping_est,
        platform=idea.platform_target,
        selling_price=idea.selling_price,
        qty=idea.qty_assumed or 100,
        moq=idea.moq,
        tiers=tiers,
        supplier=supplier,
    )
    data = _parse_data(idea)

    return templates.TemplateResponse(
        "sourcing_detail.html",
        {
            "request": request,
            "idea": idea,
            "tiers": tiers,
            "supplier": supplier,
            "analysis": analysis,
            "price_usd": to_usd(base_price, idea.currency),
            "data": data,
            "fx_rate": FX_CONV.get(idea.currency, 1.0),
            "platforms": PLATFORMS,
        },
    )


@router.post("/sourcing/{idea_id}/analyze")
def sourcing_analyze(
    idea_id: int,
    platform: str = Form("amazon"),
    selling_price: float = Form(...),
    qty: float = Form(100),
    shipping_usd: float = Form(2.5),
    db: Session = Depends(get_db),
):
    idea = db.get(ProductIdea, idea_id)
    if not idea:
        raise HTTPException(404, "Piste introuvable")

    tiers = parse_tiers(idea.price_tiers)
    price_at_qty = scraper1688.price_at_qty(tiers, qty) if tiers else None
    base_price = price_at_qty or idea.source_price

    idea.platform_target = platform
    idea.selling_price = selling_price
    idea.qty_assumed = qty
    idea.shipping_est = shipping_usd

    supplier = _supplier_dict(idea)
    analysis = compute_winning_score(
        source_price=base_price,
        currency=idea.currency,
        shipping_usd=shipping_usd,
        platform=platform,
        selling_price=selling_price,
        qty=qty,
        moq=idea.moq,
        tiers=tiers,
        supplier=supplier,
    )
    idea.winning_score = analysis["score"]
    idea.verdict = analysis["verdict"]
    idea.analysis = json.dumps(analysis, ensure_ascii=False)
    idea.status = "analyzed"
    db.commit()
    return RedirectResponse(url=f"/sourcing/{idea_id}", status_code=303)


@router.post("/sourcing/{idea_id}/refresh")
def sourcing_refresh(idea_id: int, db: Session = Depends(get_db)):
    idea = db.get(ProductIdea, idea_id)
    if not idea:
        raise HTTPException(404, "Piste introuvable")
    if not idea.source_url:
        raise HTTPException(400, "Aucun URL source")

    try:
        detail = scraper1688.get_detail(idea.source_url)
    except Exception as e:
        raise HTTPException(503, f"Scraping indisponible sur cet environnement : {e}")
    if "error" not in detail:
        tiers = detail.get("tiers", [])
        if detail.get("title"):
            idea.title = detail["title"]
        if tiers:
            idea.price_tiers = serialize_tiers(tiers)
            idea.source_price = tiers[0]["price"]
            idea.moq = tiers[0]["qty"]
        data = _parse_data(idea)
        data["logistics"] = detail.get("logistics", data.get("logistics", ""))
        data["attrs"] = detail.get("attrs", data.get("attrs", {}))
        idea.data = json.dumps(data, ensure_ascii=False)

    try:
        supplier = scraper1688.get_supplier(idea.source_url)
    except Exception as e:
        raise HTTPException(503, f"Scraping indisponible sur cet environnement : {e}")
    if "error" not in supplier:
        if supplier.get("company"):
            idea.supplier_name = supplier["company"]
        idea.supplier_verified = bool(supplier.get("verified"))
        idea.supplier_years = str(supplier["years"]) if supplier.get("years") is not None else None
        idea.repurchase_rate = f"{supplier['repurchase']}%" if supplier.get("repurchase") is not None else None

    db.commit()
    return RedirectResponse(url=f"/sourcing/{idea_id}", status_code=303)


@router.post("/sourcing/{idea_id}/reviews")
def sourcing_reviews(idea_id: int, db: Session = Depends(get_db)):
    idea = db.get(ProductIdea, idea_id)
    if not idea:
        raise HTTPException(404, "Piste introuvable")

    try:
        reviews = scraper1688.get_reviews(idea.source_url, max_count=15) if idea.source_url else {"error": "Pas d'URL"}
    except Exception as e:
        raise HTTPException(503, f"Scraping indisponible sur cet environnement : {e}")
    data = _parse_data(idea)
    data["reviews"] = reviews.get("reviews", []) if "error" not in reviews else []
    idea.data = json.dumps(data, ensure_ascii=False)
    db.commit()
    return RedirectResponse(url=f"/sourcing/{idea_id}", status_code=303)


@router.post("/sourcing/{idea_id}/import")
def sourcing_import(idea_id: int, db: Session = Depends(get_db)):
    idea = db.get(ProductIdea, idea_id)
    if not idea:
        raise HTTPException(404, "Piste introuvable")

    product = Product(
        name=idea.title[:200] if idea.title else "Produit sourcé",
        sku=f"SRC-{idea.id}",
        platform=idea.platform_target or "other",
        category=idea.keyword,
        source_url=idea.source_url,
        currency="USD",
        notes=(
            f"Source: {idea.source} ({idea.supplier_name or 'fournisseur inconnu'}) | "
            f"Prix achat: {idea.source_price} {idea.currency} | "
            f"Score: {idea.winning_score} ({idea.verdict})" if idea.winning_score is not None
            else f"Source: {idea.source} ({idea.supplier_name or 'fournisseur inconnu'})"
        ),
    )
    db.add(product)
    db.commit()
    db.refresh(product)

    idea.status = "imported"
    idea.batch_id = None  # retiré des batchs de recherche
    db.commit()
    return RedirectResponse(url=f"/simulations/new?product_id={product.id}", status_code=303)


@router.post("/sourcing/{idea_id}/delete")
def sourcing_delete(idea_id: int, db: Session = Depends(get_db)):
    idea = db.get(ProductIdea, idea_id)
    if not idea:
        raise HTTPException(404, "Piste introuvable")
    db.delete(idea)
    db.commit()
    return RedirectResponse(url="/sourcing", status_code=303)


def _supplier_dict(idea: ProductIdea) -> dict:
    years = None
    try:
        if idea.supplier_years:
            years = int(idea.supplier_years)
    except (TypeError, ValueError):
        years = None
    repurchase = None
    if idea.repurchase_rate:
        try:
            repurchase = float(idea.repurchase_rate.replace("%", "").strip())
        except (TypeError, ValueError):
            repurchase = None
    return {
        "company": idea.supplier_name,
        "verified": idea.supplier_verified,
        "years": years,
        "repurchase": repurchase,
    }


def _parse_data(idea: ProductIdea) -> dict:
    if not idea.data:
        return {}
    try:
        return json.loads(idea.data)
    except Exception:
        return {}