from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime, Boolean, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .database import Base

PLATFORMS = [
    "amazon", "shopify", "etsy", "tiktok", "ebay", "walmart", "other"
]


class ProductIdea(Base):
    """Produit sourcé (Module 1) avant intégration en tant que produit simulable."""
    __tablename__ = "product_ideas"

    id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(String, index=True, nullable=True)
    source = Column(String, default="1688")
    title = Column(String, nullable=False)
    source_url = Column(Text, nullable=True)
    keyword = Column(String, nullable=True)
    image_url = Column(Text, nullable=True)

    # Prix source (devise d'origine, ex: CNY pour 1688)
    source_price = Column(Float, nullable=True)
    moq = Column(Float, nullable=True)
    currency = Column(String, default="CNY")
    price_tiers = Column(Text, nullable=True)          # JSON [{label, qty, price}]
    shipping_est = Column(Float, nullable=True)        # estimation shipping vers destination (USD)

    # Fournisseur
    supplier_name = Column(String, nullable=True)
    supplier_location = Column(String, nullable=True)
    is_factory = Column(Boolean, default=False)
    supplier_years = Column(String, nullable=True)
    supplier_verified = Column(Boolean, default=False)
    repurchase_rate = Column(String, nullable=True)

    # Cible / analyse
    platform_target = Column(String, default="amazon")
    selling_price = Column(Float, nullable=True)       # prix de vente estimé (cible)
    qty_assumed = Column(Float, default=100)
    winning_score = Column(Float, nullable=True)
    verdict = Column(String, nullable=True)
    analysis = Column(Text, nullable=True)             # JSON détaillé du score
    data = Column(Text, nullable=True)                 # JSON : avis, attrs, logistique
    status = Column(String, default="new")             # new | analyzed | imported
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    sku = Column(String, nullable=True)
    platform = Column(String, default="other")
    category = Column(String, nullable=True)
    source_url = Column(Text, nullable=True)
    currency = Column(String, default="USD")
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    simulations = relationship("Simulation", back_populates="product", cascade="all, delete-orphan")


class CostField(Base):
    """Field configurable par l'utilisateur (coût variable ou fixe, montant ou pourcentage)."""
    __tablename__ = "cost_fields"

    id = Column(Integer, primary_key=True, index=True)
    simulation_id = Column(Integer, ForeignKey("simulations.id", ondelete="CASCADE"), nullable=False)
    label = Column(String, nullable=False)
    # "fixed" = montant unitaire fixe | "percent" = % du prix de vente
    cost_type = Column(String, default="fixed")
    value = Column(Float, default=0.0)
    # "variable" (par unité) ou "fixed" global réparti sur le volume
    nature = Column(String, default="variable")
    is_custom = Column(Boolean, default=False)

    simulation = relationship("Simulation", back_populates="costs")


class Simulation(Base):
    __tablename__ = "simulations"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    name = Column(String, nullable=False)
    selling_price = Column(Float, nullable=False)
    quantity = Column(Float, default=1.0)
    currency = Column(String, default="USD")
    # Résultats calculés
    total_cost_per_unit = Column(Float, default=0.0)
    net_profit_per_unit = Column(Float, default=0.0)
    net_margin_pct = Column(Float, default=0.0)
    breakeven_price = Column(Float, default=0.0)
    total_investment = Column(Float, default=0.0)
    total_revenue = Column(Float, default=0.0)
    total_profit = Column(Float, default=0.0)
    roi_pct = Column(Float, default=0.0)
    recommended_price = Column(Float, default=0.0)
    breakeven_qty = Column(Float, default=0.0)
    status = Column(String, default="healthy")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    product = relationship("Product", back_populates="simulations")
    costs = relationship("CostField", back_populates="simulation", cascade="all, delete-orphan", order_by="CostField.id")