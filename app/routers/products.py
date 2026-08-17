from fastapi import APIRouter, Depends, HTTPException, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import func
import os
import json

from ..database import get_db, BASE_DIR
from ..models import Product, Simulation, CostField, PLATFORMS
from ..services.simulation import (
    run_simulation, template_costs, SimulationInput, CostLine,
)

router = APIRouter()
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "app", "templates"))


@router.get("/", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    products = db.query(Product).all()
    simulations = db.query(Simulation).all()

    total_investment = sum(s.total_investment for s in simulations)
    total_revenue = sum(s.total_revenue for s in simulations)
    total_profit = sum(s.total_profit for s in simulations)
    avg_margin = (
        sum(s.net_margin_pct for s in simulations) / len(simulations)
        if simulations else 0.0
    )

    # Top produits par marge
    product_stats = []
    for p in products:
        sims = p.simulations
        if sims:
            best = max(sims, key=lambda s: s.net_margin_pct)
            product_stats.append({
                "product": p,
                "best_margin": best.net_margin_pct,
                "best_profit": best.total_profit,
                "sim_count": len(sims),
            })
    product_stats.sort(key=lambda x: x["best_margin"], reverse=True)

    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "products": products,
            "simulations": simulations,
            "product_stats": product_stats,
            "total_investment": total_investment,
            "total_revenue": total_revenue,
            "total_profit": total_profit,
            "avg_margin": avg_margin,
            "platforms": PLATFORMS,
        },
    )


@router.get("/products/new", response_class=HTMLResponse)
def new_product(request: Request):
    return templates.TemplateResponse(
        "product_form.html",
        {"request": request, "product": None, "platforms": PLATFORMS},
    )


@router.post("/products")
def create_product(
    name: str = Form(...),
    sku: str = Form(""),
    platform: str = Form("other"),
    category: str = Form(""),
    source_url: str = Form(""),
    currency: str = Form("USD"),
    notes: str = Form(""),
    db: Session = Depends(get_db),
):
    product = Product(
        name=name, sku=sku, platform=platform, category=category,
        source_url=source_url, currency=currency, notes=notes,
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    return RedirectResponse(url=f"/simulations/new?product_id={product.id}", status_code=303)


@router.get("/products/{product_id}/edit", response_class=HTMLResponse)
def edit_product(product_id: int, request: Request, db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Produit introuvable")
    return templates.TemplateResponse(
        "product_form.html",
        {"request": request, "product": product, "platforms": PLATFORMS},
    )


@router.post("/products/{product_id}")
def update_product(
    product_id: int,
    name: str = Form(...),
    sku: str = Form(""),
    platform: str = Form("other"),
    category: str = Form(""),
    source_url: str = Form(""),
    currency: str = Form("USD"),
    notes: str = Form(""),
    db: Session = Depends(get_db),
):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Produit introuvable")
    product.name = name
    product.sku = sku
    product.platform = platform
    product.category = category
    product.source_url = source_url
    product.currency = currency
    product.notes = notes
    db.commit()
    return RedirectResponse(url="/", status_code=303)


@router.post("/products/{product_id}/delete")
def delete_product(product_id: int, db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Produit introuvable")
    db.delete(product)
    db.commit()
    return RedirectResponse(url="/", status_code=303)