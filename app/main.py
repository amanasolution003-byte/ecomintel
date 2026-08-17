from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from .database import Base, engine
from .routers import products, simulations
from . import models  # noqa: F401 - enregistre les modèles

Base.metadata.create_all(bind=engine)

app = FastAPI(title="eComIntel")

app.mount("/static", StaticFiles(directory="app/static"), name="static")
app.include_router(products.router)
app.include_router(simulations.router)