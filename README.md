# Carrefour UAE MCP — unofficial

Local, single-user MCP server for Carrefour UAE groceries. The AI can find exact products, prepare a cart, and hand it over. **Only you place or pay for an order in Carrefour.** No affiliation with Carrefour or Majid Al Futtaim. This is a web UI adapter, not an official API; use only where permitted by the retailer. No private APIs, CAPTCHA bypass, network/proxy rotation, OTP forwarding, or cookie export.

## Start

Python 3.11+ with a desktop browser session. From this folder:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m playwright install chromium
```

On Windows use `.venv\Scripts\python.exe`.

### First run

Run `.venv/bin/carrefour-uae-mcp setup` (on Windows, `.venv\Scripts\carrefour-uae-mcp.exe setup`). It tells you what the AI can do and prints your live MCP config with the correct Python path. Paste that config into your local MCP host and restart it. For a no-network trial, change `live` to `demo`.

First message: **“Connect my Carrefour account so I can shop.”** The assistant opens the official sign-in page in a dedicated local browser, and you enter your credentials there. After you sign in, it can search products and add approved items to your cart. You confirm and pay on Carrefour.

If your host supports MCP prompts, pick **start_shopping**. If the host does not display a welcome message on connect, ask “How do I start shopping with Carrefour?” (calls `get_started`). Nothing opens automatically during package installation.

### Manual config

Use the absolute executable and this example for an MCP host that supports local stdio (e.g. Claude Desktop). The repository does not provide a public HTTP endpoint or a hosted ChatGPT connector.

```json
{
  "mcpServers": {
    "carrefour-uae": {
      "command": "/absolute/path/carrefour-uae-mcp/.venv/bin/python",
      "args": ["-m", "carrefour_mcp.server"],
      "env": {"CARREFOUR_MODE": "demo"}
    }
  }
}
```

1. Optional: Try **demo** first. It uses fictional items and never opens the network.
2. Set `CARREFOUR_MODE` to `live` and restart the MCP host. Ask it to call `connect_account`. Sign in yourself in the dedicated Chromium window; set your actual UAE delivery location and shopping mode there. Cookies/session stay in a local dedicated profile under `~/.carrefour-uae-mcp/browser-profile`; do not share, synchronize, or commit it. The MCP does not read or export cookies or request your credentials.
3. Say the whole list in one message: “Use Carrefour. Add Almarai full-fat fresh milk 2 L, L’usine white bread 600 g, and Kellogg’s Corn Flakes 375 g to my cart.” The AI searches each item and adds the exact matches together, without re-confirming each clearly requested item. It asks if a choice or replacement is needed. The initial adapter supports one fresh Add action per product; use the retailer cart for quantity changes, removals, and substitutions.
4. Check the exact items, quantities, substituted items, fees, slot and final total yourself. Complete checkout from the open Carrefour browser. The checkout handoff freezes the live MCP session; restart it for another shopping trip.

## Tools

| Tool | Behavior |
|---|---|
| `get_started` | Bilingual welcome, current mode and the next step. |
| `connect_account` | Opens Carrefour sign-in; no credentials through MCP. |
| `search_products` | Returns observed name, offer link, visible AED price and short-lived reference. |
| `add_shopping_list` | Adds 1–12 distinct, exact items in one call; reports what changed and stops on an uncertain update. |
| `add_one_to_cart` | Consumes one reference; rechecks product, offer and price before clicking, and checks the cart badge after. |
| `open_cart` | Opens Carrefour cart for human review; returns its URL and badge count, not a final quote. |
| `review_and_checkout` | Opens the cart for manual checkout. No payment methods, order confirmation or background purchases. |

If the site blocks access, presents verification, or changes behavior, work stops. Do not retry an unverified add before reviewing the cart. Different stores and addresses may have different pricing and stock. Use one MCP process per browser profile. Sign out in the browser when done on a shared machine.

## Validation

```sh
.venv/bin/python -m unittest discover -s tests -v
```

The test suite uses a real MCP client over stdio, local Chromium with synthetic retailer pages (if Playwright Chromium is installed, or TEST_CHROMIUM points to a working executable), and unit tests. Public Carrefour search and card/cart controls were observed in a browser; a live signed-in account, live cart mutation and checkout were not exercised.

بالعربي: المساعد يدور على المنتج ويحطّه في السلة بعد ما توافق على الصنف والسعر. تسجّل الدخول بنفسك في نافذة كارفور، وتراجع الطلب وتدفع من هناك. جرّب وضع `demo` أول.
