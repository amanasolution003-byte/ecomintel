from fastapi import APIRouter, Depends, HTTPException, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
import os
import json
from datetime import datetime

from ..database import get_db, BASE_DIR
from ..models import Product, Simulation, CostField, PLATFORMS
from ..services.simulation import (
    run_simulation, template_costs, SimulationInput, CostLine,
)
from ..services.excel_export import export_simulation, export_simulations

router = APIRouter()
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "app", "templates"))


@router.get("/simulations/new", response_class=HTMLResponse)
def new_simulation(request: Request, product_id: int, db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Produit introuvable")
    defaults = template_costs(product.platform)
    return templates.TemplateResponse(
        "simulation_form.html",
        {
            "request": request,
            "product": product,
            "simulation": None,
            "defaults": defaults,
            "platforms": PLATFORMS,
        },
    )


@router.post("/simulations")
def create_simulation(
    request: Request,
    product_id: int = Form(...),
    name: str = Form(...),
    selling_price: float = Form(...),
    quantity: float = Form(1.0),
    costs_json: str = Form("[]"),
    db: Session = Depends(get_db),
):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Produit introuvable")

    costs_data = json.loads(costs_json)
    cost_lines = [
        CostLine(
            label=c["label"],
            cost_type=c.get("cost_type", "fixed"),
            nature=c.get("nature", "variable"),
            value=float(c.get("value", 0.0)),
            is_custom=c.get("is_custom", False),
        )
        for c in costs_data
    ]

    result = run_simulation(SimulationInput(selling_price=selling_price, quantity=quantity, costs=cost_lines))

    sim = Simulation(
        product_id=product_id,
        name=name,
        selling_price=selling_price,
        quantity=quantity,
        currency=product.currency,
        total_cost_per_unit=result.per_unit_cost,
        net_profit_per_unit=result.profit_per_unit,
        net_margin_pct=result.margin_pct,
        breakeven_price=result.breakeven_price,
        total_investment=result.total_cost,
        total_revenue=result.total_revenue,
        total_profit=result.total_profit,
        roi_pct=result.roi_pct,
        recommended_price=result.recommended_price,
        breakeven_qty=result.breakeven_qty,
        status=result.status,
    )
    db.add(sim)
    db.flush()

    for c in cost_lines:
        db.add(CostField(
            simulation_id=sim.id,
            label=c.label,
            cost_type=c.cost_type,
            value=c.value,
            nature=c.nature,
            is_custom=c.is_custom,
        ))
    db.commit()
    return RedirectResponse(url=f"/simulations/{sim.id}", status_code=303)


@router.get("/simulations/{sim_id}", response_class=HTMLResponse)
def view_simulation(sim_id: int, request: Request, db: Session = Depends(get_db)):
    sim = db.get(Simulation, sim_id)
    if not sim:
        raise HTTPException(404, "Simulation introuvable")
    return templates.TemplateResponse(
        "simulation_detail.html",
        {"request": request, "simulation": sim, "product": sim.product},
    )


@router.get("/simulations/{sim_id}/export")
def export_simulation_xlsx(sim_id: int, db: Session = Depends(get_db)):
    sim = db.get(Simulation, sim_id)
    if not sim:
        raise HTTPException(404, "Simulation introuvable")
    buf = export_simulation(sim)
    filename = f"simulation_{sim.id}_{sim.name[:30]}.xlsx".replace(" ", "_").replace("/", "_")
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/simulations/export/all")
def export_all_simulations_xlsx(db: Session = Depends(get_db)):
    sims = db.query(Simulation).all()
    buf = export_simulations(sims)
    filename = f"ecomintel_simulations_{datetime.now().strftime('%Y%m%d')}.xlsx"
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/simulations/{sim_id}/delete")
def delete_simulation(sim_id: int, db: Session = Depends(get_db)):
    sim = db.get(Simulation, sim_id)
    if not sim:
        raise HTTPException(404, "Simulation introuvable")
    product_id = sim.product_id
    db.delete(sim)
    db.commit()
    return RedirectResponse(url="/", status_code=303)