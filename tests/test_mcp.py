import asyncio
import os
import subprocess
import sys
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from carrefour_mcp.store import Browser, StoreError, product_url, visible_price

HOST = "https://www.carrefouruae.com"


class TestStore(unittest.TestCase):
    def test_exact_seller_and_origin(self):
        url = product_url("/mafuae/en/milk/demo/p/1001?sellerId=0000&sid=SLOTTED&junk=no")
        self.assertEqual(url, HOST + "/mafuae/en/milk/demo/p/1001?sellerId=0000&sid=SLOTTED")
        for bad in ("https://evil.invalid/mafuae/en/milk/demo/p/1001", "//evil.invalid/a",
                    "https://www.carrefouruae.com@evil.invalid/mafuae/en/milk/demo/p/1001",
                    HOST + "/mafuae/en/app/cart", HOST + "/mafuae/en/milk/%2e%2e/p/1001"):
            with self.subTest(bad=bad), self.assertRaises(StoreError):
                product_url(bad)

    def test_discount_and_unit_price(self):
        self.assertEqual(visible_price("AED\n17.79\n18.99\nAED 4.45 per Liter"), "17.79")
        self.assertEqual(visible_price("AED 1,299.5"), "1299.50")
        self.assertIsNone(visible_price("No price"))
        self.assertIsNone(visible_price("AED 4.45 per Liter"))

    def test_browser_selectors_no_external_requests(self):
        async def run():
            from playwright.async_api import async_playwright
            async with async_playwright() as pw:
                executable = os.getenv("TEST_CHROMIUM")
                if not executable and not os.path.isfile(pw.chromium.executable_path):
                    self.skipTest("Install Playwright Chromium or set TEST_CHROMIUM to a working executable")
                chromium = await pw.chromium.launch(executable_path=executable, channel=None if executable else "chromium")
                try:
                    p = await chromium.new_page()
                    html = """
                      <a id="cart" href="/mafuae/en/app/cart">0</a>
                      <h1>&quot;Demo Milk, 2L&quot;</h1>
                      <div><a aria-label="Product image" href="/mafuae/en/milk/demo/p/1001?sellerId=0000"><img></a>
                      <button aria-label="Add to cart" onclick="cart.textContent='1';this.remove()">+</button>
                      <a href="/mafuae/en/milk/demo/p/1001?sellerId=0000">Demo Milk, 2L</a>
                      <p>AED 13.29</p></div>"""
                    async def fixture(route):
                        await route.fulfill(body=html, content_type="text/html")
                    await p.route("**/*", fixture)
                    browser = Browser()
                    async def tab():
                        return p
                    browser._tab = tab
                    products = await browser.search("Demo Milk, 2L", 8)
                    self.assertEqual(len(products), 1)
                    self.assertEqual(products[0].price_aed, "13.29")
                    result = await browser.add(products[0])
                    self.assertEqual(result["count"], 1)
                    rerun = await browser.handoff()
                    self.assertEqual(rerun["status"], "manual_review")
                    with self.assertRaises(StoreError):
                        await browser.search("Demo Milk, 2L", 8)
                finally:
                    await chromium.close()
        asyncio.run(run())


class TestSetup(unittest.TestCase):
    def test_setup_prints_live_config_and_bilingual_welcome(self):
        output = subprocess.check_output([sys.executable, "-m", "carrefour_mcp.server", "setup"], text=True)
        self.assertIn("Connect to Carrefour UAE", output)
        self.assertIn("شبّك حسابك", output)
        self.assertIn('"CARREFOUR_MODE": "live"', output)
        self.assertIn("First message:", output)


class TestMCP(unittest.IsolatedAsyncioTestCase):
    async def test_real_stdio_demo(self):
        params = StdioServerParameters(command=sys.executable, args=["-m", "carrefour_mcp.server"],
                                       env={"CARREFOUR_MODE": "demo"})
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                init = await session.initialize()
                self.assertIn("Connect to Carrefour UAE", init.instructions)
                prompts = await session.list_prompts()
                self.assertIn("start_shopping", {p.name for p in prompts.prompts})
                prompt = await session.get_prompt("start_shopping")
                self.assertTrue(prompt.messages)
                names = {t.name for t in (await session.list_tools()).tools}
                self.assertEqual(names, {"get_started", "connect_account", "search_products", "add_one_to_cart",
                                         "add_shopping_list", "open_cart", "review_and_checkout"})
                async def call(tool, args=None):
                    result = await session.call_tool(tool, args or {})
                    self.assertFalse(result.isError, result)
                    return result.structuredContent
                guide = await call("get_started")
                self.assertEqual(guide["mode"], "demo")
                self.assertIn("does not connect", guide["next_step"])
                self.assertEqual(guide["order_submission"], "manual_on_carrefour")
                self.assertEqual((await call("connect_account"))["status"], "simulated")
                ref = (await call("search_products", {"query": "milk"}))["products"][0]["product_ref"]
                self.assertEqual((await call("add_one_to_cart", {"product_ref": ref}))["status"], "simulated_added")
                self.assertEqual((await call("add_one_to_cart", {"product_ref": ref}))["status"], "stopped")
                cart = await call("review_and_checkout")
                self.assertEqual(cart["subtotal_aed"], "13.29")
                self.assertEqual(len(cart["items"]), 1)
                bread = (await call("search_products", {"query": "bread"}))["products"][0]["product_ref"]
                duplicate = await call("add_shopping_list", {"product_refs": [bread, bread]})
                self.assertEqual(duplicate["status"], "invalid_input")
                cereal = (await call("search_products", {"query": "corn flakes"}))["products"][0]["product_ref"]
                batch = await call("add_shopping_list", {"product_refs": [bread, cereal]})
                self.assertEqual(batch["status"], "list_added")
                self.assertEqual(batch["added"][0]["product"]["price_aed"], "4.89")
                self.assertEqual(len(batch["added"]), 2)
                self.assertEqual((await call("open_cart"))["subtotal_aed"], "29.68")
                replay = await call("add_shopping_list", {"product_refs": [bread]})
                self.assertEqual(replay["status"], "stopped")
                self.assertEqual((await call("search_products", {"query": "milk", "limit": 16}))["status"], "invalid_input")
