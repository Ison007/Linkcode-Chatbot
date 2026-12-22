"""linkcode-scheduling-mcp — Public, read-and-link-only Cal.com MCP server.

Tools exposed (NO booking write/create/cancel tools):
- get_available_demo_slots(days_ahead=7)
- get_official_booking_url()
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = str(Path(__file__).resolve().parents[2])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from mcp_servers.common.fastmcp_compat import create_mcp
from mcp_servers.linkcode_scheduling_mcp.calcom_client import (
    fetch_available_demo_slots,
    get_official_booking_info,
)

mcp = create_mcp("linkcode-scheduling-mcp")


@mcp.tool()
async def get_available_demo_slots(days_ahead: int = 7) -> dict[str, Any]:
    """Fetch read-only live demo slot previews from Cal.com v2 (cached 45s)."""
    result = await fetch_available_demo_slots(days_ahead=days_ahead)
    return result.model_dump()


@mcp.tool()
def get_official_booking_url() -> dict[str, Any]:
    """Return the verified official Cal.com demo booking URL and human-escape contacts."""
    return get_official_booking_info().model_dump()


if __name__ == "__main__":
    mcp.run()
