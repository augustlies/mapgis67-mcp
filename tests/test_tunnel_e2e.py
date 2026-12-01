"""Optional end-to-end test through a real SSH tunnel to a Windows bridge.

Skipped unless MAPGIS_E2E_TUNNEL=1, MAPGIS_BRIDGE_HOST/PORT point at the tunnel
endpoint, and MAPGIS_BRIDGE_TOKEN matches the Windows bridge runtime token.
This keeps the default suite hermetic while making the real link reproducible.
"""

from __future__ import annotations

import asyncio
import json
import os

import pytest

from mapgis_mcp.bridge_client import call_bridge

RUN_E2E = os.environ.get("MAPGIS_E2E_TUNNEL") == "1"


@pytest.mark.skipif(not RUN_E2E, reason="set MAPGIS_E2E_TUNNEL=1 with a live tunnel")
@pytest.mark.asyncio
async def test_real_bridge_over_tunnel() -> None:
    result = await call_bridge("mapgis.diagnose", {"check_dongle": False})
    assert result["status"] == "succeeded"
    assert result["data"]["licence_service"] == "unverified"
    platform_name = result["data"].get("bridge_platform", "")
    assert platform_name.startswith("Windows"), platform_name
