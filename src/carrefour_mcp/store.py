from __future__ import annotations

import os
import re
from dataclasses import asdict, dataclass
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

BASE = "https://www.carrefouruae.com"
PREFIX = "/mafuae/en"
HOME = BASE + PREFIX
LOGIN = HOME + "/login"
CART = HOME + "/app/cart"
ADD = "button[aria-label='Add to cart']:visible"
CART_LINK = 'a[href="/mafuae/en/app/cart"]:visible'
MONEY = re.compile(r"\bAED\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)(?![\d.,])", re.I)


class StoreError(Exception):
    """Expected failure with a safe, user-facing explanation."""


@dataclass(frozen=True)
class Product:
    name: str
    url: str
    price_aed: str | None
    add_available: bool

    def data(self) -> dict:
        return asdict(self)


def visible_price(text: str) -> str | None:
    match = next((m for m in MONEY.finditer(text)
                  if not re.match(r"[ \t]+(?:per\b|/)", text[m.end():], re.I)), None)
    return f"{Decimal(match[1].replace(',', '')):.2f}" if match else None


def product_url(value: str) -> str:
    p = urlsplit(urljoin(BASE, value))
    if (p.scheme != "https" or p.netloc != "www.carrefouruae.com"
            or not re.fullmatch(r"/mafuae/en/(?:[a-zA-Z0-9_.%~-]+/)+p/[a-zA-Z0-9_-]+/?", p.path)
            or any(segment in {".", ".."} for segment in p.path.split("/"))
            or re.search(r"%2[fFeE]|%5[cC]|%00", p.path)):
        raise StoreError("Not a Carrefour UAE product link.")
    query = urlencode([(k, v) for k, v in parse_qsl(p.query)
                       if k in {"offer", "sellerId", "sid"} and re.fullmatch(r"[\w.-]{1,128}", v)])
    return urlunsplit((p.scheme, p.netloc, p.path, query, ""))


FIXTURE = [
    Product("Demo full fat milk, 2L", HOME + "/milk/demo-milk/p/1001", "13.29", True),
    Product("Demo sliced white bread, 600g", HOME + "/bread/demo-bread/p/1002", "4.89", True),
    Product("Demo corn flakes, 375g", HOME + "/cereal/demo-corn-flakes/p/1003", "11.50", True),
]


class Demo:
    mode = "demo"

    def __init__(self):
        self.items: dict[str, Product] = {}

    async def connect(self):
        return {"mode": self.mode, "status": "simulated", "message": "No retailer account or network used."}

    async def search(self, query, limit):
        return [p for p in FIXTURE if query.casefold() in p.name.casefold()][:limit]

    async def add(self, product):
        if product.url in self.items:
            raise StoreError("This demo product is already in the cart.")
        self.items[product.url] = product
        return {"mode": self.mode, "status": "simulated_added", "product": product.data()}

    async def cart(self):
        return {"mode": self.mode, "status": "simulated", "items": [p.data() for p in self.items.values()],
                "subtotal_aed": f"{sum(Decimal(p.price_aed) for p in self.items.values()):.2f}"}

    async def close(self):
        pass


class Browser:
    mode = "live"

    def __init__(self):
        self._pw = None
        self._context = None
        self._page = None
        self._handoff = False

    async def close(self):
        try:
            if self._context:
                await self._context.close()
        finally:
            if self._pw:
                await self._pw.stop()
            self._context = self._pw = self._page = None

    async def _tab(self):
        if self._page and not self._page.is_closed():
            return self._page
        if not self._context:
            from playwright.async_api import async_playwright
            profile = Path.home() / ".carrefour-uae-mcp" / "browser-profile"
            profile.mkdir(mode=0o700, parents=True, exist_ok=True)
            if os.name != "nt":
                profile.parent.chmod(0o700)
                profile.chmod(0o700)
            self._pw = await async_playwright().start()
            try:
                self._context = await self._pw.chromium.launch_persistent_context(
                    str(profile), headless=False, locale="en-AE",
                )
            except Exception:
                await self.close()
                raise StoreError("Could not open the local browser. Install Chromium per the README and close other copies.") from None
            self._context.set_default_timeout(7000)
        self._page = self._context.pages[0] if self._context.pages else await self._context.new_page()
        return self._page

    async def _accessible(self, page):
        parsed = urlsplit(page.url)
        if parsed.scheme != "https" or parsed.netloc != "www.carrefouruae.com":
            raise StoreError("The browser left Carrefour UAE. Complete any legitimate sign-in yourself; no action taken.")
        if await page.get_by_text(re.compile(
            r"verify (?:that )?you are human|checking your browser|access denied|unusual traffic|security check",
            re.I)).first.is_visible():
            raise StoreError("Carrefour is restricting access or needs verification. Automation stopped.")
        if await page.locator("iframe[src*='captcha' i]:visible").count():
            raise StoreError("Retailer verification detected. Automation stopped.")

    async def _go(self, url):
        page = await self._tab()
        if self._handoff:
            raise StoreError("Cart handed to the user. Finish or close checkout; restart this MCP session before making changes.")
        # Check the existing page first to avoid navigating away from a verification or human checkout.
        if page.url != "about:blank":
            await self._accessible(page)
            if re.search(r"/(?:checkout|payment)(?:/|$)", urlsplit(page.url).path, re.I):
                self._handoff = True
                raise StoreError("Checkout is open; automation has stopped.")
            if urlsplit(page.url).path.rstrip("/") == PREFIX + "/login" and url != LOGIN:
                raise StoreError("Finish signing in in the local browser first.")
        response = await page.goto(url, wait_until="domcontentloaded", timeout=20000)
        if response and response.status >= 400:
            raise StoreError(f"Carrefour returned HTTP {response.status}. No retry or bypass attempted.")
        await self._accessible(page)
        return page

    async def connect(self):
        await self._go(LOGIN)
        return {"mode": self.mode, "status": "manual_sign_in", "url": LOGIN,
                "message": "Sign in directly in the opened browser and set your UAE delivery location. Do not share credentials or codes with the AI."}

    async def _cards(self, query):
        return await self._go(HOME + "/search?" + urlencode({"keyword": query}))

    async def _extract(self, page, limit):
        locator = page.locator("a[href*='/p/']:visible")
        await locator.first.wait_for()
        raw = await locator.evaluate_all(
            """(links, limit) => {
               const results = [];
               const seen = new Set();
               for (const a of links) {
                 const name = a.innerText.trim();
                 const href = a.getAttribute('href');
                 if (!name || !href || seen.has(href)) continue;
                 const card = a.parentElement;
                 if (!card || card.querySelectorAll('a[href*="/p/"]').length > 2) continue;
                 seen.add(href);
                 results.push({name, href, text: card.innerText,
                   add: [...card.querySelectorAll('button[aria-label="Add to cart"]')]
                     .some(b => !b.disabled && b.getClientRects().length > 0)});
                 if (results.length >= limit) break;
               }
               return results;
            }""", limit)
        products = []
        for entry in raw:
            try:
                products.append(Product(entry["name"][:180], product_url(entry["href"]),
                                        visible_price(entry["text"]), entry["add"]))
            except StoreError:
                continue
        return products

    async def search(self, query, limit):
        from playwright.async_api import TimeoutError as PWTimeout
        page = await self._cards(query)
        try:
            await page.get_by_role("heading", name=f'"{query}"', exact=True).wait_for()
            return await self._extract(page, limit)
        except PWTimeout:
            await self._accessible(page)
            if await page.get_by_text(re.compile(r"no results found for", re.I)).first.is_visible():
                return []
            raise StoreError("No verified search results loaded. Check the local browser for cookie, location or sign-in prompts.") from None

    async def _badge(self, page):
        badge = page.locator(CART_LINK)
        if await badge.count() != 1:
            raise StoreError("Could not identify the Carrefour cart counter; no action taken.")
        value = (await badge.inner_text()).strip()
        if not value.isascii() or not value.isdigit():
            raise StoreError("Cart counter is not an exact number; no action taken.")
        return int(value)

    async def add(self, product):
        page = await self._cards(product.name)
        if await page.locator('a[href="/mafuae/en/login"]:visible').count():
            raise StoreError("Sign in to your Carrefour account in the local browser before changing the cart.")
        await page.get_by_role("heading", name=f'"{product.name}"', exact=True).wait_for()
        candidates = await self._extract(page, 30)
        refreshed = next((x for x in candidates if x.url == product.url and x.name == product.name), None)
        if not refreshed or not refreshed.add_available or refreshed.price_aed != product.price_aed:
            raise StoreError("Offer, price, or cart control changed. Search again; nothing added.")
        links = page.locator("a[href*='/p/']:visible").filter(
            has_text=re.compile(r"^\s*" + re.escape(product.name) + r"\s*$"))
        matches = []
        for link in await links.all():
            try:
                if product_url(await link.get_attribute("href") or "") == product.url:
                    matches.append(link)
            except StoreError:
                continue
        if len(matches) != 1:
            raise StoreError("Could not uniquely match the exact product and seller. Nothing added.")
        button = matches[0].locator("..").locator(ADD)
        if await button.count() != 1 or not await button.is_enabled():
            raise StoreError("Exact add control unavailable; nothing added.")
        before = await self._badge(page)
        try:
            await button.click()
            await page.wait_for_function(
                """([selector, count]) => [...document.querySelectorAll(selector)]
                   .filter(a => a.getClientRects().length).some(a => a.innerText.trim() === String(count))""",
                arg=['a[href="/mafuae/en/app/cart"]', before + 1], timeout=7000)
            await self._accessible(page)
        except Exception:
            raise StoreError("Cart update not verified. It may have succeeded; inspect the retailer cart before retrying.") from None
        if await self._badge(page) != before + 1:
            raise StoreError("Cart update ambiguous. Inspect the retailer cart before retrying.")
        return {"mode": self.mode, "status": "cart_counter_increased",
                "count": before + 1, "product": refreshed.data(), "cart_url": CART}

    async def cart(self):
        page = await self._go(CART)
        count = await self._badge(page)
        return {"mode": self.mode, "status": "cart_open", "cart_count": count, "url": CART,
                "message": "Review actual items, final price, fees, substitutions, and delivery slot in Carrefour. No order placed."}

    async def handoff(self):
        summary = await self.cart()
        self._handoff = True
        return {**summary, "status": "manual_review", "message":
                "You control the local browser now. Review the full order and confirm/pay yourself. This MCP will not submit it."}
