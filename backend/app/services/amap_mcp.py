"""
高德地图 MCP 客户端（Streamable HTTP）。
规范见 docs/高德地图-MCP-工具开发规范.md
"""
import asyncio
import json
from typing import Any, Optional

from app.config import AmapMcpConfig

# MCP SDK: streamable HTTP client + ClientSession
try:
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    from mcp.types import TextContent
except ImportError:
    ClientSession = None
    streamable_http_client = None
    TextContent = None


def _amap_url(key: str) -> str:
    return f"https://mcp.amap.com/mcp?key={key}"


async def call_tool_async(cfg: AmapMcpConfig, tool_name: str, arguments: dict[str, Any]) -> str:
    """
    异步调用高德 MCP 工具，返回工具输出的文本（如 JSON 字符串）。
    """
    if not cfg.key:
        raise ValueError("高德 MCP key 未配置")
    if ClientSession is None or streamable_http_client is None:
        raise RuntimeError("请安装 mcp 包: pip install mcp")

    url = _amap_url(cfg.key)
    result_text = ""

    async with streamable_http_client(url) as (read_stream, write_stream, _):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            result = await session.call_tool(tool_name, arguments=arguments)
            for content in result.content:
                if isinstance(content, TextContent):
                    result_text += content.text
            if result.is_error and not result_text:
                result_text = json.dumps({"error": True, "message": "MCP tool call failed"})
    return result_text


def call_tool(cfg: AmapMcpConfig, tool_name: str, arguments: dict[str, Any]) -> str:
    """同步包装：调用高德 MCP 工具。"""
    return asyncio.run(call_tool_async(cfg, tool_name, arguments))
