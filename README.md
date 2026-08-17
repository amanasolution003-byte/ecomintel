# eComIntel — Assistant e-commerce intelligent

Logiciel d'aide à la décision pour e-commerçants : **sourcing** (détection de winning products) et **simulation de rentabilité** (achat → vente).

## Modules

### Module 1 — Sourcing & Winning Products (`/sourcing`)

Recherche de produits à la source (1688) et scoring de potentiel :

- **Recherche 1688** : mot-clé, filtre région fournisseur, filtre « usines uniquement ».
- **Import par URL** : analyse un produit 1688 directement (paliers de prix, MOQ).
- **Comparateur** : résultats triés par prix pour comparer modèles/vendeurs.
- **Score Winning Product (0-100)** basé sur :
  - le potentiel de marge (réutilise les templates de coûts du Module 2),
  - l'effet de volume (écart de prix entre paliers),
  - la fiabilité du fournisseur (usine vérifiée, années d'activité, taux de retour),
  - la testabilité (MOQ).
- **Backoffice fabricant** : vérification usine, années, taux de retour clients.
- **Avis clients** : extraction d'avis qualitatifs (filtre les « bons » avis automatiques).
- **Lien Module 1 → 2** : un clic crée le produit et ouvre la simulation de rentabilité.
- **Export Excel** : comparatif d'un lot de recherche (`/sourcing/batch/{id}/export`) ou toutes les pistes (`/sourcing/export/all`).

Le scraper utilise `DrissionPage` (navigateur Chromium). En local, un navigateur s'ouvre pendant les scans — c'est normal. En cas de captcha 1688, cliquez sur « 🔓 Débloquer 1688 » puis passez le captcha dans la fenêtre avant de relancer. En hébergement web, le scraper fonctionne en **mode headless** si un navigateur Chromium est disponible, sinon le scoring et l'import manuel restent utilisables.

```bash
# Taux de change indicatifs (service sourcing.py)
CNY ≈ 0.14 USD
```

### Module 2 — Compta & Simulation

Simule le profit d'un produit en incluant tous les coûts :

- Coût produit, shipping, fulfillment, stockage
- Commissions plateforme (Amazon, Shopify, Etsy, TikTok, eBay, Walmart)
- Publicité, retours, frais bancaires
- Champs **personnalisables** (montant, % du prix, coût global fixe)

Calculs automatiques (en direct dans le formulaire) :
- Coût unitaire, profit unitaire, marge nette (%), ROI, seuil de rentabilité
- **Prix conseillé** (prix de vente pour atteindre une marge nette de 30 %)
- **Point mort** (quantité à vendre pour couvrir les frais globaux fixes)
- Investissement total, revenu total, statut (Sain / À surveiller / Risqué / Perte)

**Export Excel** : détail d'une simulation (`/simulations/{id}/export`) ou toutes les simulations (`/simulations/export/all`).

## Lancement local

```bash
pip install -r requirements.txt
python run.py
```

Ouvrir http://127.0.0.1:8000

## Accès externe (tunnel Cloudflare)

```bash
cloudflared tunnel --url http://127.0.0.1:8000
```

Une URL publique `*.trycloudflare.com` est générée (valable tant que le processus tourne). Pour une URL stable, utilisez un *named tunnel* avec un domaine Cloudflare.

## Déploiement web

L'application est prête pour l'hébergement (Railway, Render, Fly.io, etc.) :

- **Procfile** : `gunicorn app.main:app -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:${PORT:-8000}`
- **Dockerfile** : image `python:3.13-slim`, build automatique du projet.
- **Base de données** : par défaut SQLite (`ecomintel.db`) dans le dossier du projet ; pour un hébergement avec stockage persistant, définissez `DATABASE_URL` (ex: PostgreSQL) ou `ECOMINTEL_DB_PATH`.

```bash
# Railway / Render (zero-config grâce au Procfile)
git push

# Docker
docker build -t ecomintel .
docker run -p 8000:8000 ecomintel
```

> ℹ️ Le scraping 1688 nécessite un navigateur Chromium. Sur les plateformes gratuites il peut être indisponible : l'outil fonctionne alors en mode scoring/import manuel et les exports Excel restent actifs.