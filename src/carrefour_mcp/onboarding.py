"""First-run copy shared by the CLI and the MCP host."""

import json
import sys

EN = "Connect to Carrefour UAE. Your AI can find products and add your approved items to the cart. You review and place the order on Carrefour."
AR = "شبّك حسابك في كارفور الإمارات. المساعد بيدور على المنتجات ويضيف اللي توافق عليه للسلة. إنت تراجع الطلب وتأكد الدفع من كارفور."
FIRST_MESSAGE = {
    "en": "Use Carrefour: add the 2 L Almarai full-fat milk, 600 g L’usine white bread, and 375 g Kellogg’s Corn Flakes to my cart.",
    "ar": "استخدم كارفور وحط في السلة حليب المراعي كامل الدسم ٢ لتر، خبز لوزين أبيض ٦٠٠ غرام، وكورن فليكس كيلوغز ٣٧٥ غرام.",
}


def start_info(mode: str) -> dict:
    return {
        "mode": mode,
        "status": "getting_started",
        "intro_en": EN,
        "intro_ar": AR,
        "next_step": (
            "The demo does not connect to Carrefour. Switch CARREFOUR_MODE to live and restart the MCP host to sign in."
            if mode == "demo"
            else "Ask the assistant to connect your account. Sign in and choose your delivery location in the official page it opens. "
                 "Do not enter credentials in the chat."
        ),
        "example_prompt": FIRST_MESSAGE,
        "order_submission": "manual_on_carrefour",
    }


def setup() -> None:
    """Print a live host config. This command never launches a browser or uses the network."""
    config = {
        "mcpServers": {
            "carrefour-uae": {
                "command": sys.executable,
                "args": ["-m", "carrefour_mcp.server"],
                "env": {"CARREFOUR_MODE": "live"},
            }
        }
    }
    print(EN)
    print(AR)
    print("\nAdd this config to your local MCP host, then restart it:\n")
    print(json.dumps(config, indent=2))
    print("\nFirst message:", FIRST_MESSAGE["en"])
    print("Or:", FIRST_MESSAGE["ar"])
    print("Sign in only on Carrefour's page. For a no-network trial, change live to demo.")
