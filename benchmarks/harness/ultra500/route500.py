"""Single provider, single model. The API reports the base ID for the router."""

from urllib.parse import urlsplit
import swebench_container_runtime as rt

SPEC = "fireworks/deepseek-1214-ultrafast"
MODEL = "accounts/fireworks/routers/deepseek-v4p1-flash-1214-ultrafast"
BASE = "accounts/fireworks/models/deepseek-v4p1-flash-1214"


def require_route(route, conn):
    if (route["provider"], route["model"], route["effort"], route["web"]) != (
        "fireworks",
        MODEL,
        "high",
        "offline",
    ):
        raise ValueError("Unexpected route")
    if (
        urlsplit(conn[0]).hostname != "api.fireworks.ai"
        or urlsplit(conn[0]).scheme != "https"
    ):
        raise ValueError("Unexpected endpoint")


def price(stats):
    if stats.get("partial_usage") or stats.get("metered") != stats.get("requests"):
        return None
    if not rt.telemetry.valid_counts(stats):
        return None
    return round(
        (
            (stats["input"] - stats["cached"]) * 0.375
            + stats["cached"] * 0.0075
            + stats["output"] * 1.50
        )
        / 1e6,
        11,
    )
