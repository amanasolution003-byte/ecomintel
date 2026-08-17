from dataclasses import dataclass, field
from typing import List, Dict

# Modèles de coûts par plateforme (basés sur les skills profit-margin-calculator)
# Chaque coût: label, type (fixed=montant/unité, percent=% du prix de vente),
# nature (variable=par unité, fixed=global/réparti), valeur par défaut
PLATFORM_TEMPLATES: Dict[str, List[Dict]] = {
    "amazon": [
        {"label": "Coût produit (FOB)", "cost_type": "fixed", "nature": "variable", "value": 6.00},
        {"label": "Shipping entrant (vers FBA)", "cost_type": "fixed", "nature": "variable", "value": 1.50},
        {"label": "Frais FBA fulfillment", "cost_type": "fixed", "nature": "variable", "value": 5.50},
        {"label": "Stockage FBA / mois", "cost_type": "fixed", "nature": "variable", "value": 0.30},
        {"label": "Commission plateforme (referral)", "cost_type": "percent", "nature": "variable", "value": 15.0},
        {"label": "Publicité / marketing", "cost_type": "percent", "nature": "variable", "value": 10.0},
        {"label": "Retours", "cost_type": "percent", "nature": "variable", "value": 3.0},
        {"label": "Emballage / étiquettes", "cost_type": "fixed", "nature": "variable", "value": 0.50},
        {"label": "Frais bancaires / transaction", "cost_type": "percent", "nature": "variable", "value": 2.9},
    ],
    "shopify": [
        {"label": "Coût produit (FOB)", "cost_type": "fixed", "nature": "variable", "value": 12.00},
        {"label": "Shipping entrant (vers 3PL)", "cost_type": "fixed", "nature": "variable", "value": 1.00},
        {"label": "Fulfillment 3PL", "cost_type": "fixed", "nature": "variable", "value": 4.50},
        {"label": "Stockage 3PL / mois", "cost_type": "fixed", "nature": "variable", "value": 0.40},
        {"label": "Frais de paiement (Stripe/PayPal)", "cost_type": "percent", "nature": "variable", "value": 2.9},
        {"label": "Frais fixe par transaction", "cost_type": "fixed", "nature": "variable", "value": 0.30},
        {"label": "Publicité / marketing", "cost_type": "percent", "nature": "variable", "value": 25.0},
        {"label": "Abonnement plateforme / mois", "cost_type": "fixed", "nature": "fixed", "value": 29.0},
        {"label": "Frais bancaires / transaction", "cost_type": "percent", "nature": "variable", "value": 1.5},
    ],
    "etsy": [
        {"label": "Coût produit", "cost_type": "fixed", "nature": "variable", "value": 8.00},
        {"label": "Shipping / matières", "cost_type": "fixed", "nature": "variable", "value": 3.00},
        {"label": "Frais d'inscription (listing)", "cost_type": "fixed", "nature": "variable", "value": 0.20},
        {"label": "Commission transaction (6.5%)", "cost_type": "percent", "nature": "variable", "value": 6.5},
        {"label": "Frais de paiement", "cost_type": "percent", "nature": "variable", "value": 3.0},
        {"label": "Frais fixe de paiement", "cost_type": "fixed", "nature": "variable", "value": 0.25},
        {"label": "Publicité (Etsy Ads)", "cost_type": "percent", "nature": "variable", "value": 8.0},
    ],
    "tiktok": [
        {"label": "Coût produit", "cost_type": "fixed", "nature": "variable", "value": 7.00},
        {"label": "Shipping entrant", "cost_type": "fixed", "nature": "variable", "value": 1.20},
        {"label": "Commission plateforme", "cost_type": "percent", "nature": "variable", "value": 6.0},
        {"label": "Commission affiliés", "cost_type": "percent", "nature": "variable", "value": 15.0},
        {"label": "Fulfillment (FBT)", "cost_type": "fixed", "nature": "variable", "value": 4.00},
        {"label": "Retours", "cost_type": "percent", "nature": "variable", "value": 8.0},
        {"label": "Frais bancaires / transaction", "cost_type": "percent", "nature": "variable", "value": 2.5},
    ],
    "ebay": [
        {"label": "Coût produit", "cost_type": "fixed", "nature": "variable", "value": 5.00},
        {"label": "Shipping entrant", "cost_type": "fixed", "nature": "variable", "value": 1.00},
        {"label": "Frais d'inscription", "cost_type": "fixed", "nature": "variable", "value": 0.35},
        {"label": "Commission finale (13%)", "cost_type": "percent", "nature": "variable", "value": 13.0},
        {"label": "Frais de paiement", "cost_type": "percent", "nature": "variable", "value": 2.9},
        {"label": "Frais fixe de paiement", "cost_type": "fixed", "nature": "variable", "value": 0.30},
        {"label": "Emballage / expédition", "cost_type": "fixed", "nature": "variable", "value": 2.00},
    ],
    "walmart": [
        {"label": "Coût produit", "cost_type": "fixed", "nature": "variable", "value": 6.00},
        {"label": "Shipping entrant", "cost_type": "fixed", "nature": "variable", "value": 1.50},
        {"label": "Frais WFS fulfillment", "cost_type": "fixed", "nature": "variable", "value": 4.80},
        {"label": "Stockage WFS / mois", "cost_type": "fixed", "nature": "variable", "value": 0.50},
        {"label": "Commission plateforme", "cost_type": "percent", "nature": "variable", "value": 15.0},
        {"label": "Publicité (Walmart Connect)", "cost_type": "percent", "nature": "variable", "value": 8.0},
        {"label": "Frais bancaires / transaction", "cost_type": "percent", "nature": "variable", "value": 2.0},
    ],
    "other": [
        {"label": "Coût produit", "cost_type": "fixed", "nature": "variable", "value": 10.00},
        {"label": "Shipping", "cost_type": "fixed", "nature": "variable", "value": 2.00},
        {"label": "Frais bancaires / transaction", "cost_type": "percent", "nature": "variable", "value": 3.0},
    ],
}


@dataclass
class CostLine:
    label: str
    cost_type: str  # "fixed" | "percent"
    nature: str     # "variable" | "fixed" (global)
    value: float
    is_custom: bool = False

    @property
    def is_percent(self) -> bool:
        return self.cost_type == "percent"


@dataclass
class SimulationInput:
    selling_price: float
    quantity: float
    costs: List[CostLine] = field(default_factory=list)


@dataclass
class SimulationResult:
    per_unit_cost: float
    total_cost: float
    total_revenue: float
    total_profit: float
    profit_per_unit: float
    margin_pct: float
    breakeven_price: float
    fixed_costs_total: float
    variable_costs_total: float
    roi_pct: float
    status: str
    recommended_price: float = 0.0
    breakeven_qty: float = 0.0
    lines: List[Dict] = field(default_factory=list)


def run_simulation(input_data: SimulationInput, target_margin_pct: float = 30.0) -> SimulationResult:
    price = input_data.selling_price
    qty = input_data.quantity

    variable_unit_costs = 0.0
    percent_costs = 0.0
    percent_pct_total = 0.0
    fixed_global_costs = 0.0
    lines = []

    for c in input_data.costs:
        if c.cost_type == "percent":
            amount = price * c.value / 100.0
            percent_costs += amount
            percent_pct_total += c.value
            lines.append({"label": c.label, "amount": round(amount, 2), "is_percent": True})
        elif c.nature == "fixed":
            fixed_global_costs += c.value
            lines.append({"label": c.label, "amount": round(c.value, 2), "is_global_fixed": True})
        else:
            variable_unit_costs += c.value
            lines.append({"label": c.label, "amount": round(c.value, 2)})

    fixed_per_unit = fixed_global_costs / qty if qty > 0 else 0.0
    per_unit_cost = variable_unit_costs + percent_costs + fixed_per_unit

    total_cost = per_unit_cost * qty
    total_revenue = price * qty
    total_profit = total_revenue - total_cost
    profit_per_unit = total_profit / qty if qty > 0 else 0.0
    margin_pct = (total_profit / total_revenue * 100.0) if total_revenue > 0 else 0.0

    # Seuil de rentabilité : prix unitaire où le profit = 0
    unit_cost_without_percent = variable_unit_costs + fixed_per_unit
    breakeven_price = unit_cost_without_percent / (1 - percent_costs / price) if price > 0 else 0.0
    if price == 0:
        breakeven_price = 0.0

    # Prix conseillé : prix unitaire pour atteindre la marge cible (ex: 30%)
    # P - (varUnit + P * %total/100 + fixedPerUnit) = cible * P
    # P * (1 - %total/100 - cible) = varUnit + fixedPerUnit
    pct_fraction = percent_pct_total / 100.0
    denom = 1.0 - pct_fraction - target_margin_pct / 100.0
    recommended_price = (unit_cost_without_percent / denom) if denom > 0 else 0.0

    # Point mort : quantité à vendre pour couvrir les frais globaux fixes
    margin_per_unit = price - per_unit_cost
    breakeven_qty = 0.0
    if margin_per_unit > 0 and fixed_global_costs > 0:
        breakeven_qty = fixed_global_costs / margin_per_unit

    roi_pct = (total_profit / total_cost * 100.0) if total_cost > 0 else 0.0

    if margin_pct > 20:
        status = "healthy"
    elif margin_pct >= 5:
        status = "warning"
    elif margin_pct >= 0:
        status = "danger"
    else:
        status = "loss"

    return SimulationResult(
        per_unit_cost=round(per_unit_cost, 2),
        total_cost=round(total_cost, 2),
        total_revenue=round(total_revenue, 2),
        total_profit=round(total_profit, 2),
        profit_per_unit=round(profit_per_unit, 2),
        margin_pct=round(margin_pct, 2),
        breakeven_price=round(breakeven_price, 2),
        fixed_costs_total=round(fixed_global_costs, 2),
        variable_costs_total=round(variable_unit_costs + percent_costs, 2),
        roi_pct=round(roi_pct, 2),
        status=status,
        recommended_price=round(recommended_price, 2) if recommended_price > 0 else 0.0,
        breakeven_qty=round(breakeven_qty, 1) if breakeven_qty > 0 else 0.0,
        lines=lines,
    )


def template_costs(platform: str) -> List[CostLine]:
    return [CostLine(**item) for item in PLATFORM_TEMPLATES.get(platform, PLATFORM_TEMPLATES["other"])]