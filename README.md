# eComIntel — Assistant e-commerce intelligent

Logiciel d'aide à la décision pour e-commerçants : **simulation de rentabilité** (achat → vente) et **sourcing** (détection de winning products).

## Module Compta & Simulation

Simule le profit d'un produit en incluant tous les coûts :
- Coût produit, shipping, fulfillment, stockage
- Commissions plateforme (Amazon, Shopify, Etsy, TikTok, eBay, Walmart)
- Publicité, retours, frais bancaires
- Champs **personnalisables** (montant, % du prix, coût global fixe)

Calculs automatiques : coût unitaire, marge nette, ROI, seuil de rentabilité, investissement total.

## Lancement local

```bash
pip install -r requirements.txt
python run.py
```

Ouvrir http://127.0.0.1:8000

## Déploiement

Sur Railway/Render : `gunicorn app.main:app -k uvicorn.workers.UvicornWorker` avec les commandes du fichier `requirements.txt`.
