from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
import os

from .database import Base, engine, BASE_DIR
from .routers import products, simulations, sourcing
from . import models  # noqa: F401 - enregistre les modèles

Base.metadata.create_all(bind=engine)

app = FastAPI(title="eComIntel")

STATIC_DIR = os.path.join(BASE_DIR, "app", "static")
os.makedirs(STATIC_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.include_router(products.router)
app.include_router(simulations.router)
app.include_router(sourcing.router)