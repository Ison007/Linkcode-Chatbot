"""Zero-dependency FastMCP compatibility helper.

Uses real `fastmcp.FastMCP` whenever `fastmcp>=2.0.0` is installed (required for standalone
MCP stdio/SSE hosting). When running in-process unit tests or FastAPI without `fastmcp`
installed, provides a minimal `.tool()` registration shim so pure service functions remain
importable and testable.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


class _LocalMCPShim:
    def __init__(self, name: str) -> None:
        self.name = name
        self._tools: dict[str, Callable[..., Any]] = {}

    def tool(self) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        def _decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
            self._tools[fn.__name__] = fn
            return fn

        return _decorator

    def run(self, *_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError(
            f"fastmcp>=2.0.0 is required to run standalone MCP server '{self.name}'. "
            "Install it with: pip install 'fastmcp>=2.0.0'"
        )


def create_mcp(name: str) -> Any:
    try:
        from fastmcp import FastMCP

        return FastMCP(name)
    except ImportError:
        return _LocalMCPShim(name)
