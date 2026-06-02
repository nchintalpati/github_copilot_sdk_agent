"""ADK 2.0 plugin demonstrating the plugin system: logs each tool's latency.

NOTE: plugin tool hooks are KEYWORD-ONLY and use param names `tool_args` / `result`
(different from agent-level callbacks which are positional `args` / `tool_response`).
"""
from __future__ import annotations

import logging
import time
from typing import Any, Optional

from google.adk.plugins import BasePlugin
from google.adk.tools import BaseTool, ToolContext

logger = logging.getLogger("repochat.latency")


class LatencyPlugin(BasePlugin):
    def __init__(self) -> None:
        super().__init__(name="latency_logger")
        self._starts: dict[int, float] = {}

    async def before_tool_callback(
        self, *, tool: BaseTool, tool_args: dict[str, Any], tool_context: ToolContext
    ) -> Optional[dict]:
        self._starts[id(tool_context)] = time.perf_counter()
        return None

    async def after_tool_callback(
        self, *, tool: BaseTool, tool_args: dict[str, Any],
        tool_context: ToolContext, result: dict
    ) -> Optional[dict]:
        start = self._starts.pop(id(tool_context), None)
        if start is not None:
            logger.info("tool %s took %.1f ms", tool.name, (time.perf_counter() - start) * 1000)
        return None
