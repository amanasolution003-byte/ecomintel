"""Scraper 1688 pour le Module Sourcing.

Portage de la logique du skill 1688-scraper-mcp (server.py) en fonctions
réutilisables par l'application eComIntel. Nécessite DrissionPage et un
navigateur Chromium/Chrome installé.
"""
from __future__ import annotations

import os
import re
import time
import urllib.parse
from typing import Dict, List, Optional

try:
    from DrissionPage import ChromiumPage, ChromiumOptions
    DRISSION_AVAILABLE = True
except ImportError:
    DRISSION_AVAILABLE = False

_browser: Optional[ChromiumPage] = None

FACTORY_KEYWORDS = ["厂", "工厂", "加工", "源头", "牛头", "生产"]
CORE_ATTR_KEYS = ["材质", "规格", "产地", "适用", "重量", "尺寸", "颜色", "品牌"]
SECURITY_ERR = {"error": "AUTH_REQUIRED"}
USER_DATA_DIRNAME = "drission_user_data"
USER_DATA_PATH = os.path.join(os.path.dirname(__file__), "..", "..", USER_DATA_DIRNAME)

# En mode web/hébergé, on force le navigateur en headless (WSGI) sauf si défini autrement
HEADLESS = os.environ.get("ECOMINTEL_URL", "").strip() != "" or os.environ.get("ECOMINTEL_HEADLESS", "").strip() != ""


def _kill_zombie_browsers() -> None:
    """Tue les processus Chrome zombies liés au profil du projet (port 9222 bloqué)."""
    if os.name != "nt":
        return
    try:
        import subprocess

        target = USER_DATA_PATH.lower()
        ps = subprocess.run(
            ["wmic", "process", "where", "name='chrome.exe'", "get", "ProcessId,CommandLine", "/format:csv"],
            capture_output=True, text=True, timeout=15,
        )
        for line in ps.stdout.splitlines():
            if target not in line.lower():
                continue
            parts = [p.strip() for p in line.split(",") if p.strip().isdigit()]
            for pid in parts:
                try:
                    subprocess.run(["taskkill", "/PID", pid, "/F"], capture_output=True, timeout=10)
                except Exception:
                    pass
    except Exception:
        pass


def browser() -> ChromiumPage:
    """Retourne une instance de navigateur partagée (avec profil persistant)."""
    global _browser
    if _browser is not None:
        try:
            _ = _browser.title
            return _browser
        except Exception:
            _browser = None

    if not DRISSION_AVAILABLE:
        raise RuntimeError(
            "DrissionPage n'est pas installé. Installez-le avec : pip install DrissionPage"
        )

    _kill_zombie_browsers()
    co = ChromiumOptions()
    os.makedirs(USER_DATA_PATH, exist_ok=True)
    co.set_user_data_path(USER_DATA_PATH)
    co.headless(HEADLESS)
    co.auto_port()
    co.set_argument("--disable-blink-features=AutomationControlled")
    co.set_argument("--disable-infobars")
    co.set_argument("--no-first-run")
    co.set_argument("--no-default-browser-check")
    co.set_pref("profile.managed_default_content_settings.images", 2)
    _browser = ChromiumPage(co)
    return _browser


def is_security_blocked(page) -> bool:
    try:
        url = page.url
        if "login.1688.com" in url or "login.taobao.com" in url or "punish" in url:
            return True
        title = page.title
        if "验证码" in title or "安全验证" in title:
            return True
        # Captcha anglais (Alibaba / Made-in-China / DHgate / Amazon)
        title_low = (title or "").lower()
        if "captcha" in title_low or "security check" in title_low or "verify you" in title_low:
            return True
        if page.ele('x://*[contains(text(), "滑块") or contains(text(), "验证码") or contains(text(), "安全验证")]', timeout=2):
            return True
    except Exception:
        return False
    return False


def _to_float(text):
    """Extrait le premier nombre positif d'une chaîne. Retourne None sinon."""
    m = re.search(r"(\d+(?:\.\d+)?)", text or "")
    return float(m.group(1)) if m else None


def _parse_tiers(raw_list: List[str]) -> List[Dict]:
    """Convertit des lignes '≥2件 ¥5.20' en dicts {label, qty, price}."""
    tiers: List[Dict] = []
    for raw in raw_list:
        qty = _to_float(raw.split("件")[0] if "件" in raw else raw)
        price = _to_float(raw)
        if price is None:
            continue
        tiers.append({"label": raw.strip(), "qty": qty, "price": price})
    # Tri croissant par quantité
    tiers.sort(key=lambda t: t["qty"] or 0)
    return tiers


def price_at_qty(tiers: List[Dict], qty: float) -> Optional[float]:
    """Prix par unité au volume demandé (dernier palier ≤ qty)."""
    if not tiers:
        return None
    best = tiers[0]["price"]
    for t in tiers:
        if t["qty"] is not None and t["qty"] <= qty:
            best = t["price"]
        elif t["qty"] is not None and t["qty"] > qty:
            break
    return best


def search_products(
    keyword: str,
    page_num: int = 1,
    location_filter: str = "",
    only_factory: bool = False,
    max_results: int = 20,
) -> Dict:
    """Recherche des produits sur 1688. Retourne {count, items}."""
    if not DRISSION_AVAILABLE:
        return {"error": "DrissionPage n'est pas installé"}

    page = browser()
    encoded_kw = urllib.parse.quote(keyword)
    page.get(
        f"https://s.1688.com/selloffer/offer_search.htm?keywords={encoded_kw}&beginPage={page_num}"
    )
    page.wait.load_start()
    time.sleep(5)

    if is_security_blocked(page):
        return dict(SECURITY_ERR)

    page.scroll.to_bottom()
    time.sleep(2)

    results: List[Dict] = []
    try:
        offer_list = (
            page.eles(".search-offer-item")
            or page.eles(".sm-offer-item")
            or page.eles(".offer-list-row-offer")
            or page.eles('x://div[contains(@class, "offer-card")]')
        )

        for offer in offer_list:
            if len(results) >= max_results:
                break

            text_content = offer.text or ""

            if location_filter and location_filter not in text_content:
                continue
            if only_factory and not any(kw in text_content for kw in FACTORY_KEYWORDS):
                continue

            title_ele = offer.ele(".offer-title-row") or offer.ele(".title") or offer.ele(".offer-title")
            if not title_ele:
                continue

            title = (title_ele.text or "").strip()
            url = (
                title_ele.attr("href")
                or (title_ele.ele("tag:a").attr("href") if title_ele.ele("tag:a") else None)
                or (offer.ele("tag:a").attr("href") if offer.ele("tag:a") else None)
            )

            price_ele = offer.ele(".offer-price-row") or offer.ele(".price")
            price_text = (price_ele.text.replace("\n", "").replace(" ", "") if price_ele else "")

            comp_ele = offer.ele(".offer-shop-row") or offer.ele(".company-name")
            company = comp_ele.text.strip() if comp_ele else ""

            img_ele = offer.ele("tag:img")
            image_url = img_ele.attr("src") if img_ele else None

            min_price = _to_float(price_text)

            results.append({
                "title": title,
                "url": _abs_url(url),
                "price_text": price_text,
                "source_price": min_price,
                "company": company,
                "is_factory": any(kw in text_content for kw in FACTORY_KEYWORDS),
                "image_url": image_url,
            })

        return {"count": len(results), "items": results}
    except Exception as e:
        return {"error": f"Erreur lors de la recherche : {str(e)}"}


def _abs_url(href: Optional[str]) -> Optional[str]:
    if not href:
        return None
    href = href.strip()
    if href.startswith("//"):
        return "https:" + href
    if href.startswith("http"):
        return href
    return "https://detail.1688.com" + href if href.startswith("/") else href


def update_auth_cookie(url: str = "https://login.1688.com/") -> str:
    """Ouvre le navigateur (60 s) pour laisser l'utilisateur passer le captcha ou se connecter."""
    page = browser()
    page.get(url)
    time.sleep(60)
    return "done"


def get_detail(url: str) -> Dict:
    """Récupère titre, paliers de prix, expédition et attributs clés."""
    if not DRISSION_AVAILABLE:
        return {"error": "DrissionPage n'est pas installé"}

    page = browser()
    page.get(url)
    page.wait.load_start()
    time.sleep(3)

    if is_security_blocked(page):
        return dict(SECURITY_ERR)

    result: Dict = {"title": "", "tiers": [], "logistics": "", "attrs": {}}
    try:
        title_ele = page.ele(".title-text", timeout=2) or page.ele(".title", timeout=2)
        if title_ele:
            result["title"] = title_ele.text or ""

        price_blocks = page.eles(".price-item") or page.eles('x://div[contains(@class, "ladder-price")]//div[contains(@class, "item")]')
        raw_tiers: List[str] = []
        for block in price_blocks:
            b_ele = block.ele(".price-title", timeout=1) or block.ele(".unit", timeout=1)
            p_ele = block.ele(".price-value", timeout=1) or block.ele(".value", timeout=1)
            if b_ele and p_ele:
                raw_tiers.append(f"{b_ele.text}: {p_ele.text}")
        if raw_tiers:
            result["tiers"] = _parse_tiers(raw_tiers)

        log_ele = page.ele('x://*[contains(text(), "快递")]/..', timeout=1) or page.ele(".express-info", timeout=1)
        if log_ele:
            result["logistics"] = (log_ele.text or "").replace("\n", " ")

        attr_els = page.eles(".offer-attr-item")
        for el in attr_els[:12]:
            k = el.ele(".name", timeout=1)
            v = el.ele(".value", timeout=1)
            if k and v and any(ck in (k.text or "") for ck in CORE_ATTR_KEYS):
                result["attrs"][(k.text or "").strip()] = (v.text or "").strip()

        return result
    except Exception as e:
        return {"error": f"Erreur lors du détail : {str(e)}"}


def get_supplier(url: str) -> Dict:
    """Backoffice fournisseur : nom, vérification, années, taux de retour."""
    if not DRISSION_AVAILABLE:
        return {"error": "DrissionPage n'est pas installé"}

    page = browser()
    page.get(url)
    time.sleep(3)

    if is_security_blocked(page):
        return dict(SECURITY_ERR)

    sd: Dict = {"company": "", "verified": False, "years": None, "repurchase": None}
    try:
        body_text = ""
        body = page.ele("tag:body", timeout=3)
        if body:
            body_text = body.text or ""

        name_ele = page.ele(".company-name", timeout=2) or page.ele(".shop-name", timeout=2)
        if name_ele:
            sd["company"] = (name_ele.text or "").strip()

        sd["verified"] = any(k in body_text for k in ["源头工厂", "实力商家", "超级工厂"])

        m = re.search(r"(\d+)\s*年", body_text)
        if m:
            sd["years"] = int(m.group(1))

        rm = re.search(r"回头率[：:]\s*([\d.]+)%?", body_text)
        if not rm:
            rep = page.ele('x://*[contains(text(), "回头率")]/../*[contains(@class, "value")]', timeout=1)
            if rep:
                rv = _to_float(rep.text)
                rm = rv is not None
                if rm:
                    sd["repurchase"] = rv
        if rm and not sd["repurchase"]:
            sd["repurchase"] = float(rm.group(1))

        return sd
    except Exception as e:
        return {"error": f"Erreur lors du backoffice : {str(e)}"}


def get_reviews(url: str, max_count: int = 15) -> Dict:
    """Extrait des avis qualitatifs (filtre les 'bonnes notes' automatiques)."""
    if not DRISSION_AVAILABLE:
        return {"error": "DrissionPage n'est pas installé"}

    page = browser()
    page.get(url)
    page.wait.load_start()
    time.sleep(5)

    if is_security_blocked(page):
        return dict(SECURITY_ERR)

    more_btn = page.ele(".evaluation-more") or page.ele('x://*[contains(text(), "全部评价")]', timeout=2)
    if more_btn:
        try:
            more_btn.click()
            time.sleep(3)
        except Exception:
            pass

    valid: List[str] = []
    pain_points = ["粉尘", "尘", "化粉", "碎", "散", "结团", "粘底", "臭", "味道", "坏", "漏"]

    try:
        pages = 0
        while len(valid) < max_count and pages < 3:
            items = page.eles(".review-content") or page.eles(".content-text") or page.eles(".comment-item")
            if not items:
                break
            for item in items:
                text = (item.text or "").strip()
                if len(text) < 10:
                    continue
                if any(k in text for k in pain_points) or len(text) > 40:
                    valid.append(text[:200])
                if len(valid) >= max_count:
                    break
            pages += 1
            next_btn = page.ele('x://button[contains(text(), "下一页")]') or page.ele(".next-page")
            if next_btn and next_btn.is_enabled():
                next_btn.click()
                time.sleep(2)
            else:
                break

        return {"total": len(valid), "reviews": valid}
    except Exception as e:
        return {"error": f"Erreur lors des avis : {str(e)}"}