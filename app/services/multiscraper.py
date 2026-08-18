"""Scraping multi-plateformes fournisseurs (Alibaba, Made-in-China, DHgate).

Chaque plateforme expose un "adaptateur" : construction de l'URL de recherche,
parsing des résultats, extraction du détail produit et ouverture du chat vendeur.
Réutilise le navigateur DrissionPage partagé (même profil/cookies que 1688).
"""
from __future__ import annotations

import time
import urllib.parse
from typing import Dict, List, Optional

from .scraper1688 import browser, is_security_blocked, search_products as _scraper1688_search, get_detail as _scraper1688_detail

# Source -> devise dans laquelle la plateforme affiche ses prix
SOURCES = {
    "1688": {"name": "1688 (国内)", "currency": "CNY"},
    "alibaba": {"name": "Alibaba", "currency": "USD"},
    "made_in_china": {"name": "Made-in-China", "currency": "USD"},
    "dhgate": {"name": "DHgate", "currency": "USD"},
}


def _to_float(text: Optional[str]) -> Optional[float]:
    import re

    if not text:
        return None
    m = re.search(r"(\d+(?:[.,]\d+)?)", text.replace(" ", ""))
    if not m:
        return None
    return float(m.group(1).replace(",", "."))


def _abs_url(href: Optional[str], base: Optional[str] = None) -> Optional[str]:
    if not href:
        return None
    href = href.strip()
    if href.startswith("//"):
        return "https:" + href
    if href.startswith("http"):
        return href
    if href.startswith("/"):
        from urllib.parse import urlsplit, urlunsplit

        if base:
            parts = urlsplit(base)
            return urlunsplit((parts.scheme, parts.netloc, href, "", ""))
        return "https://www.alibaba.com" + href
    return href


# ---------------------------------------------------------------------------
# 1. Alibaba (international, en USD)
# ---------------------------------------------------------------------------
def _alibaba_search(keyword: str, page_num: int, max_results: int) -> Dict:
    page = browser()
    encoded = urllib.parse.quote(keyword)
    url = (
        f"https://www.alibaba.com/trade/search?fsb=y&IndexArea=product_en"
        f"&SearchText={encoded}&page={page_num}"
    )
    page.get(url)
    page.wait.load_start()
    time.sleep(5)

    if is_security_blocked(page):
        return {"error": "AUTH_REQUIRED"}

    page.scroll.to_bottom()
    time.sleep(2)

    items: List[Dict] = []
    cards = (
        page.eles(".search-card-container .fy23-search-card")
        or page.eles(".m-gallery-product-item-v2")
        or page.eles('.x-card, [class*="product-card"], div[class*="offer-card"]')
    )

    for card in cards:
        if len(items) >= max_results:
            break
        try:
            title_ele = (
                card.ele('.search-card-e-title, .title, a[title]', timeout=1)
                or card.ele("tag:a", timeout=1)
            )
            if not title_ele:
                continue
            title = (title_ele.attr("title") or title_ele.text or "").strip()
            if not title:
                continue
            url_ = _abs_url(title_ele.attr("href"))

            price_ele = (
                card.ele('.search-card-e-price-main, .gallery-offer-price, [class*="price"]', timeout=1)
            )
            price_text = (price_ele.text or "").replace("\n", " ").strip() if price_ele else ""

            company_ele = card.ele('.search-card-e-company, .company-name, [class*="company"]', timeout=1)
            company = (company_ele.text or "").strip() if company_ele else ""

            img_ele = card.ele("tag:img", timeout=1)
            image_url = img_ele.attr("src") if img_ele else None

            items.append({
                "title": title[:200],
                "url": url_,
                "price_text": price_text,
                "source_price": _to_float(price_text.split("-")[0]),
                "company": company,
                "is_factory": any(k in (card.text or "") for k in ["Factory", "Manufacturer", "厂家", "工厂"]),
                "image_url": image_url,
            })
        except Exception:
            continue

    return {"count": len(items), "items": items}


def _alibaba_detail(url: str) -> Dict:
    page = browser()
    page.get(url)
    page.wait.load_start()
    time.sleep(4)

    if is_security_blocked(page):
        return {"error": "AUTH_REQUIRED"}

    result: Dict = {"title": "", "tiers": [], "logistics": "", "attrs": {}}
    try:
        title_ele = page.ele(".title-text, h1, .product-title", timeout=2)
        if title_ele:
            result["title"] = (title_ele.text or "").strip()

        price_ele = page.ele('.product-price .price, .price-container .price, [class*="price-main"]', timeout=2)
        if price_ele:
            p = _to_float(price_ele.text)
            if p:
                result["tiers"] = [{"label": "Prix unitaire", "qty": 1, "price": p}]

        attr_els = page.eles('.product-attr-item, .attributes-section li, [class*="attribute"]')
        for el in attr_els[:12]:
            txt = (el.text or "").strip()
            if ":" in txt and len(txt) < 120:
                k, v = txt.split(":", 1)
                result["attrs"][k.strip()] = v.strip()

        return result
    except Exception as e:
        return {"error": f"Erreur lors du détail Alibaba : {str(e)}"}


def _alibaba_chat_url(product_url: str) -> str:
    """Retourne l'URL de la page produit (le chat 'Contact Supplier' s'y ouvre)."""
    return product_url or "https://message.alibaba.com/"


# ---------------------------------------------------------------------------
# 2. Made-in-China (international, en USD)
# ---------------------------------------------------------------------------
def _mic_search(keyword: str, page_num: int, max_results: int) -> Dict:
    page = browser()
    encoded = urllib.parse.quote(keyword)
    url = f"https://www.made-in-china.com/products-search.do?word={encoded}&page={page_num}"
    page.get(url)
    page.wait.load_start()
    time.sleep(5)

    if is_security_blocked(page):
        return {"error": "AUTH_REQUIRED"}

    items: List[Dict] = []
    cards = page.eles(".search-result-list .tab-item, .product-list li, [class*='product-cell']")
    if not cards:
        cards = page.eles(".item, .cell-container")

    for card in cards:
        if len(items) >= max_results:
            break
        try:
            title_ele = card.ele(".detail-title, a[title], .product-name", timeout=1) or card.ele("tag:a", timeout=1)
            if not title_ele:
                continue
            title = (title_ele.attr("title") or title_ele.text or "").strip()
            if not title:
                continue
            url_ = _abs_url(title_ele.attr("href"), url)

            price_ele = card.ele(".product-price, .price, .rf-price", timeout=1)
            price_text = (price_ele.text or "").replace("\n", " ").strip() if price_ele else ""

            comp_ele = card.ele(".company, .supplier-name", timeout=1)
            company = (comp_ele.text or "").strip() if comp_ele else ""

            img_ele = card.ele("tag:img", timeout=1)
            image_url = img_ele.attr("src") if img_ele else None

            items.append({
                "title": title[:200],
                "url": url_,
                "price_text": price_text,
                "source_price": _to_float(price_text.split("-")[0]),
                "company": company,
                "is_factory": any(k in (card.text or "") for k in ["Factory", "Manufacturer", "厂家", "工厂"]),
                "image_url": image_url,
            })
        except Exception:
            continue

    return {"count": len(items), "items": items}


def _mic_detail(url: str) -> Dict:
    page = browser()
    page.get(url)
    page.wait.load_start()
    time.sleep(4)

    if is_security_blocked(page):
        return {"error": "AUTH_REQUIRED"}

    result: Dict = {"title": "", "tiers": [], "logistics": "", "attrs": {}}
    try:
        title_ele = page.ele("h1, .product-detail-title, .dd-title", timeout=2)
        if title_ele:
            result["title"] = (title_ele.text or "").strip()

        price_ele = page.ele(".price-offer span, .product-price, [class*='price']", timeout=2)
        if price_ele:
            p = _to_float(price_ele.text)
            if p:
                result["tiers"] = [{"label": "Prix unitaire", "qty": 1, "price": p}]
        return result
    except Exception as e:
        return {"error": f"Erreur lors du détail Made-in-China : {str(e)}"}


def _mic_chat_url(product_url: str) -> str:
    return product_url or "https://www.made-in-china.com/"


# ---------------------------------------------------------------------------
# 3. DHgate (international, en USD)
# ---------------------------------------------------------------------------
def _dhgate_search(keyword: str, page_num: int, max_results: int) -> Dict:
    page = browser()
    encoded = urllib.parse.quote(keyword)
    url = f"https://www.dhgate.com/wholesale/search.do?SearchText={encoded}&pageNo={page_num}"
    page.get(url)
    page.wait.load_start()
    time.sleep(5)

    if is_security_blocked(page):
        return {"error": "AUTH_REQUIRED"}

    items: List[Dict] = []
    cards = page.eles(".productListContUl li, .product-list li, [class*='product']")

    for card in cards:
        if len(items) >= max_results:
            break
        try:
            title_ele = card.ele(".proTitle a, .product-title a, a[title]", timeout=1) or card.ele("tag:a", timeout=1)
            if not title_ele:
                continue
            title = (title_ele.attr("title") or title_ele.text or "").strip()
            if not title:
                continue
            url_ = _abs_url(title_ele.attr("href"), url)

            price_ele = card.ele(".salePrice, .price, [class*='Price']", timeout=1)
            price_text = (price_ele.text or "").replace("\n", " ").strip() if price_ele else ""

            company = ""
            comp_ele = card.ele(".sellerName, .shop-name", timeout=1)
            if comp_ele:
                company = (comp_ele.text or "").strip()

            img_ele = card.ele("tag:img", timeout=1)
            image_url = img_ele.attr("src") if img_ele else None

            items.append({
                "title": title[:200],
                "url": url_,
                "price_text": price_text,
                "source_price": _to_float(price_text.split("-")[0]),
                "company": company,
                "is_factory": False,
                "image_url": image_url,
            })
        except Exception:
            continue

    return {"count": len(items), "items": items}


def _dhgate_detail(url: str) -> Dict:
    page = browser()
    page.get(url)
    page.wait.load_start()
    time.sleep(4)

    if is_security_blocked(page):
        return {"error": "AUTH_REQUIRED"}

    result: Dict = {"title": "", "tiers": [], "logistics": "", "attrs": {}}
    try:
        title_ele = page.ele("h1, .product-title, [class*='title']", timeout=2)
        if title_ele:
            result["title"] = (title_ele.text or "").strip()

        price_ele = page.ele(".price, .salePrice, [class*='price']", timeout=2)
        if price_ele:
            p = _to_float(price_ele.text)
            if p:
                result["tiers"] = [{"label": "Prix unitaire", "qty": 1, "price": p}]
        return result
    except Exception as e:
        return {"error": f"Erreur lors du détail DHgate : {str(e)}"}


def _dhgate_chat_url(product_url: str) -> str:
    return product_url or "https://www.dhgate.com/"


# ---------------------------------------------------------------------------
# Registre des adaptateurs
# ---------------------------------------------------------------------------
ADAPTERS = {
    "1688": {
        "search": lambda kw, pg, mx, **kw2: _scraper1688_search(
            keyword=kw, page_num=pg, max_results=mx,
            location_filter=kw2.get("location_filter", ""),
            only_factory=kw2.get("only_factory", False)),
        "detail": lambda url: _scraper1688_detail(url),
        "chat_url": lambda url: url or "https://login.1688.com/",
    },
    "alibaba": {
        "search": _alibaba_search,
        "detail": _alibaba_detail,
        "chat_url": _alibaba_chat_url,
    },
    "made_in_china": {
        "search": _mic_search,
        "detail": _mic_detail,
        "chat_url": _mic_chat_url,
    },
    "dhgate": {
        "search": _dhgate_search,
        "detail": _dhgate_detail,
        "chat_url": _dhgate_chat_url,
    },
}


def get_source_info(source: str) -> Dict:
    if source not in SOURCES:
        return {"name": source, "currency": "USD"}
    return SOURCES[source]


def search(source: str, keyword: str, page_num: int = 1, max_results: int = 20, **kwargs) -> Dict:
    adapter = ADAPTERS.get(source)
    if not adapter:
        return {"count": 0, "items": [], "error": f"Plateforme inconnue : {source}"}
    try:
        return adapter["search"](keyword, page_num, max_results, **kwargs)
    except TypeError:
        return adapter["search"](keyword, page_num, max_results)


def get_detail(source: str, url: str) -> Dict:
    adapter = ADAPTERS.get(source)
    if not adapter:
        return {"error": f"Plateforme inconnue : {source}"}
    return adapter["detail"](url)


def chat_url(source: str, product_url: Optional[str]) -> str:
    """URL où démarrer la discussion avec le vendeur (page produit / messagerie)."""
    adapter = ADAPTERS.get(source)
    if not adapter:
        return product_url or ""
    return adapter["chat_url"](product_url or "")


AUTH_URLS = {
    "1688": "https://login.1688.com/",
    "alibaba": "https://www.alibaba.com/",
    "made_in_china": "https://www.made-in-china.com/",
    "dhgate": "https://www.dhgate.com/",
}


def auth_url(source: str) -> str:
    """URL où ouvrir le navigateur pour passer le captcha / login de la source."""
    return AUTH_URLS.get(source, "https://www.alibaba.com/")


def open_chat(source: str, product_url: Optional[str]) -> str:
    """Ouvre la page de discussion avec le vendeur et renvoie l'URL affichée."""
    from .scraper1688 import browser

    page = browser()
    target = chat_url(source, product_url)
    page.get(target)
    page.wait.load_start()
    return page.url