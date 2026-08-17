"""Service de scoring 'winning product' et logique de sourcing (Module 1).

Le score (0-100) combine :
- le potentiel de marge (basé sur le module simulation + coût source + shipping)
- l'effet de volume (écart entre paliers de prix)
- la fiabilité du fournisseur (usine certifiée, années, taux de retour)
- la testabilité (MOQ)
"""
from __future__ import annotations

import json
from typing import Dict, List, Optional

from .simulation import PLATFORM_TEMPLATES, CostLine, SimulationInput, run_simulation, template_costs

# Taux de change indicatifs (1 unité devise -> USD)
FX_RATES = {
    "CNY": 0.14,
    "USD": 1.0,
    "EUR": 1.08,
    "GBP": 1.27,
    "JPY": 0.0067,
}

DEFAULT_SHIPPING_USD = 2.5
DEFAULT_MARKUP = 3.5  # prix de vente estimé = coût produit * markup (si non fourni)


def to_usd(amount: Optional[float], currency: str = "CNY") -> float:
    if amount is None:
        return 0.0
    rate = FX_RATES.get(currency, FX_RATES["USD"])
    return amount * rate


def estimate_selling_price(price: Optional[float], currency: str, platform: str = "amazon") -> float:
    """Prix de vente estimé par défaut : markup sur le coût produit converti."""
    usd_price = to_usd(price, currency)
    if usd_price <= 0:
        return 0.0
    # Les plateformes à bas prix (etsy/tiktok) supportent un markup plus faible
    lower_markup = {"etsy": 2.5, "tiktok": 2.5, "ebay": 2.5, "walmart": 3.0}
    markup = lower_markup.get(platform, DEFAULT_MARKUP)
    return round(usd_price * markup, 2)


def _margin_points(margin_pct: float) -> int:
    if margin_pct >= 60:
        return 40
    if margin_pct >= 45:
        return 35
    if margin_pct >= 30:
        return 28
    if margin_pct >= 20:
        return 20
    if margin_pct >= 10:
        return 12
    if margin_pct >= 0:
        return 5
    return 0


def _volume_points(tiers: List[Dict], min_price: Optional[float]) -> int:
    """Note l'effet de volume : réduction entre le plus petit et le plus grand volume."""
    if not tiers or len(tiers) < 2 or not min_price:
        return 8  # valeur neutre si données incomplètes
    max_qty_price = None
    for t in tiers:
        if t.get("price"):
            max_qty_price = t["price"]
    if not max_qty_price or max_qty_price <= 0:
        return 8
    discount = (min_price - max_qty_price) / min_price * 100
    if discount >= 35:
        return 20
    if discount >= 25:
        return 16
    if discount >= 15:
        return 12
    if discount >= 5:
        return 8
    return 4


def _supplier_points(supplier: Dict) -> int:
    points = 0
    if supplier.get("verified"):
        points += 10
    years = supplier.get("years")
    if years is not None:
        if years >= 8:
            points += 10
        elif years >= 5:
            points += 7
        elif years >= 3:
            points += 4
        else:
            points += 1
    else:
        points += 3  # inconnu -> neutre
    repurchase = supplier.get("repurchase")
    if repurchase is not None:
        if repurchase >= 50:
            points += 5
        elif repurchase >= 30:
            points += 3
        else:
            points += 1
    else:
        points += 2
    return min(points, 25)


def _moq_points(moq: Optional[float]) -> int:
    if moq is None or moq <= 0:
        return 7  # inconnu -> neutre
    if moq <= 50:
        return 15
    if moq <= 100:
        return 13
    if moq <= 300:
        return 10
    if moq <= 500:
        return 8
    if moq <= 1000:
        return 5
    if moq <= 5000:
        return 2
    return 1


def verdict_for(score: float) -> str:
    if score >= 80:
        return "excellent"
    if score >= 65:
        return "fort"
    if score >= 50:
        return "modere"
    if score >= 35:
        return "faible"
    return "eviter"


def compute_winning_score(
    *,
    source_price: Optional[float],
    currency: str = "CNY",
    shipping_usd: Optional[float] = None,
    platform: str = "amazon",
    selling_price: Optional[float] = None,
    qty: float = 100,
    moq: Optional[float] = None,
    tiers: Optional[List[Dict]] = None,
    supplier: Optional[Dict] = None,
) -> Dict:
    """Calcule le score winning product et le détail des composantes."""
    usd_price = to_usd(source_price, currency)
    shipping = shipping_usd if shipping_usd is not None else DEFAULT_SHIPPING_USD
    selling = selling_price if selling_price and selling_price > 0 else estimate_selling_price(source_price, currency, platform)

    tiers = tiers or []
    supplier = supplier or {}

    # Simulation de marge à partir du template de la plateforme cible
    costs: List[CostLine] = []
    for c in template_costs(platform):
        label = c.label
        if "produit" in label.lower() or "fob" in label.lower():
            # Coût produit = prix d'achat converti + shipping
            base_line = CostLine(label="Coût produit (FOB + shipping)", cost_type="fixed", nature="variable", value=round(usd_price + shipping, 3), is_custom=c.is_custom)
            costs.append(base_line)
            continue
        costs.append(c)

    qty_used = qty if qty and qty > 0 else 100
    result = run_simulation(SimulationInput(selling_price=selling, quantity=qty_used, costs=costs))

    margin = result.margin_pct
    margin_pts = _margin_points(margin)
    volume_pts = _volume_points(tiers, source_price)
    supplier_pts = _supplier_points(supplier)
    moq_pts = _moq_points(moq)

    total = margin_pts + volume_pts + supplier_pts + moq_pts
    verdict = verdict_for(total)

    return {
        "score": round(total, 1),
        "verdict": verdict,
        "components": {
            "margin": {"points": margin_pts, "max": 40, "margin_pct": round(margin, 1)},
            "volume": {"points": volume_pts, "max": 20},
            "supplier": {"points": supplier_pts, "max": 25},
            "moq": {"points": moq_pts, "max": 15, "moq": moq},
        },
        "parameters": {
            "product_cost_usd": round(usd_price, 2),
            "shipping_usd": round(shipping, 2),
            "aquisition_cost_usd": round(usd_price + shipping, 2),
            "selling_price_usd": selling,
            "qty": qty_used,
        },
        "simulation": {
            "margin_pct": round(margin, 1),
            "roi_pct": result.roi_pct,
            "profit_per_unit_usd": result.profit_per_unit,
            "breakeven_usd": result.breakeven_price,
        },
    }


def enrich_with_supplier(analysis: Dict, supplier: Dict) -> Dict:
    """Ajoute les infos fournisseur au détail d'analyse."""
    analysis["supplier"] = supplier
    return analysis


def tiers_price_for_qty(tiers: List[Dict], qty: float) -> Optional[float]:
    from .scraper1688 import price_at_qty

    return price_at_qty(tiers, qty)


def serialize_tiers(tiers: List[Dict]) -> str:
    return json.dumps(tiers, ensure_ascii=False)


def parse_tiers(raw: Optional[str]) -> List[Dict]:
    if not raw:
        return []
    try:
        return json.loads(raw)
    except Exception:
        return []