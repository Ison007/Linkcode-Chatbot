"""Read-only demo slot lookup & official booking info (via linkcode_scheduling_mcp Cal.com v2)."""

from __future__ import annotations

from fastapi import APIRouter, Query, Request

router = APIRouter(prefix="/api", tags=["slots"])


@router.get("/slots")
async def get_demo_slots(
    request: Request,
    days_ahead: int = Query(default=7, ge=1, le=30),
) -> dict:
    bridge = request.app.state.bridge
    return await bridge.fetch_demo_slots(days_ahead=days_ahead)


@router.get("/booking-info")
async def get_booking_info(request: Request) -> dict:
    return request.app.state.bridge.get_booking_info()
