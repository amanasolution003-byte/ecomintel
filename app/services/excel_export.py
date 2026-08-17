"""Exports Excel pour les Modules 1 (Sourcing) et 2 (Simulation)."""
from __future__ import annotations

from datetime import datetime
from io import BytesIO
from typing import Iterable, List

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(color="FFFFFF", bold=True)
TOTAL_FILL = PatternFill("solid", fgColor="DDEBF7")
CURRENCY = "USD"

STATUS_LABELS = {
    "healthy": "Sain",
    "warning": "À surveiller",
    "danger": "Risqué",
    "loss": "Perte",
}
VERDICT_LABELS = {
    "excellent": "Excellent",
    "fort": "Fort",
    "modere": "Modéré",
    "faible": "Faible",
    "eviter": "À éviter",
}


def _wb_bytes(wb: Workbook) -> BytesIO:
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def _write_table(ws, start_row: int, headers: List[str], rows: Iterable, col_widths=None):
    """Écrit un en-tête stylisé + lignes. Retourne la ligne suivante libre."""
    for c, h in enumerate(headers, start=1):
        cell = ws.cell(row=start_row, column=c, value=h)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
    r = start_row
    for row in rows:
        r += 1
        for c, v in enumerate(row, start=1):
            ws.cell(row=r, column=c, value=v)
    if col_widths:
        for i, w in enumerate(col_widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = w
    return r + 1


def export_simulation(sim) -> BytesIO:
    """Export le détail d'une simulation (Module 2)."""
    product = sim.product
    wb = Workbook()
    ws = wb.active
    ws.title = "Simulation"

    ws.merge_cells("A1:B1")
    ws["A1"] = f"eComIntel — Simulation « {sim.name} »"
    ws["A1"].font = Font(bold=True, size=14)

    info = [
        ("Produit", product.name),
        ("Plateforme", product.platform),
        ("SKU", product.sku or "—"),
        ("Devise", sim.currency),
        ("Prix de vente unitaire", sim.selling_price),
        ("Quantité (volume)", sim.quantity),
        ("Créé le", sim.created_at.strftime("%d/%m/%Y %H:%M") if sim.created_at else "—"),
    ]
    ws.append([])
    r0 = ws.max_row
    for k, v in info:
        ws.append([k, v])
        ws.cell(row=ws.max_row, column=1).font = Font(bold=True)

    # Détail des coûts
    rows = []
    for c in sim.costs:
        if c.cost_type == "percent":
            rows.append([c.label, "% du prix de vente", c.value, sim.selling_price * c.value / 100])
        elif c.nature == "fixed":
            rows.append([f"{c.label} (global)", "Global fixe", c.value, c.value / sim.quantity])
        else:
            rows.append([c.label, "Montant / unité", c.value, c.value])
    next_row = _write_table(
        ws,
        r0 + 2,
        ["Charge", "Type", "Valeur", "Impact / unité"],
        rows,
        [35, 22, 14, 16],
    )
    ws.cell(row=next_row, column=1, value="Coût total par unité").font = Font(bold=True)
    ws.cell(row=next_row, column=3, value="" )
    ws.cell(row=next_row, column=4, value=sim.total_cost_per_unit).font = Font(bold=True)

    # Résultats
    results = [
        ("Coût total par unité", sim.total_cost_per_unit),
        ("Profit par unité", sim.net_profit_per_unit),
        ("Marge nette (%)", sim.net_margin_pct),
        ("Seuil de rentabilité", sim.breakeven_price),
        ("Prix conseillé (marge 30%)", sim.recommended_price),
        ("Point mort (quantité)", sim.breakeven_qty),
        ("Investissement total", sim.total_investment),
        ("Revenu total", sim.total_revenue),
        ("Profit total", sim.total_profit),
        ("ROI (%)", sim.roi_pct),
        ("Statut", STATUS_LABELS.get(sim.status, sim.status)),
    ]
    next_row += 1
    for k, v in results:
        ws.cell(row=next_row, column=1, value=k).font = Font(bold=True)
        ws.cell(row=next_row, column=2, value=v)
        if isinstance(v, float):
            ws.cell(row=next_row, column=2).number_format = "#,##0.00"
        next_row += 1

    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 26
    return _wb_bytes(wb)


def export_simulations(sims: List) -> BytesIO:
    """Export un lot de simulations sous forme de tableau (Module 2)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Simulations"

    headers = ["Simulation", "Produit", "Plateforme", "Prix vente", "Quantité",
               "Coût/unité", "Profit/unité", "Marge %", "Investissement", "Revenu",
               "Profit total", "ROI %", "Statut", "Date"]
    rows = []
    for s in sims:
        rows.append([
            s.name, s.product.name if s.product else "—", s.product.platform if s.product else "—",
            s.selling_price, s.quantity, s.total_cost_per_unit, s.net_profit_per_unit,
            s.net_margin_pct, s.total_investment, s.total_revenue, s.total_profit,
            s.roi_pct, STATUS_LABELS.get(s.status, s.status),
            s.created_at.strftime("%d/%m/%Y") if s.created_at else "—",
        ])
    _write_table(ws, 1, headers, rows, [28, 30, 14, 12, 10, 12, 12, 10, 14, 14, 14, 10, 14, 12])
    for r in range(2, ws.max_row + 1):
        for c in range(4, 13):
            cell = ws.cell(row=r, column=c)
            if isinstance(cell.value, float):
                cell.number_format = "#,##0.00"
    ws.freeze_panes = "A2"
    return _wb_bytes(wb)


def export_product_ideas(ideas: List, include_analysis: bool = True) -> BytesIO:
    """Export des pistes sourcing (Module 1) sous forme de tableau."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Pistes sourcing"

    headers = ["Titre", "Source", "Mot-clé", "Prix source", "Devise", "MOQ",
               "Fournisseur", "Usine vérifiée", "Plateforme cible",
               "Prix de vente estimé", "Score", "Verdict", "URL"]
    if include_analysis:
        headers.append("Status")
    rows = []
    for i in ideas:
        row = [
            i.title, i.source, i.keyword or "—", i.source_price, i.currency,
            i.moq or "—", i.supplier_name or "—",
            "Oui" if i.supplier_verified else "Non",
            i.platform_target or "—", i.selling_price,
            i.winning_score if i.winning_score is not None else "—",
            VERDICT_LABELS.get(i.verdict, i.verdict or "—"),
            i.source_url or "—",
        ]
        if include_analysis:
            row.append(i.status)
        rows.append(row)
    _write_table(ws, 1, headers, rows, [50, 10, 14, 12, 10, 10, 22, 14, 14, 14, 10, 12, 42, 12])
    ws.freeze_panes = "A2"
    return _wb_bytes(wb)