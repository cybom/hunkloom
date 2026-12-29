"""Small stdio-only MCP server. The caller cannot override the repository root."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from . import __version__
from .pack import build
from .source import InputError, read_workspace

VERSION = "2025-06-18"
TOOL = {
    "name": "review_context",
    "description": "Read tracked Git changes and select related source and tests for review. Never writes files.",
    "annotations": {"readOnlyHint": True, "openWorldHint": False},
    "inputSchema": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "maxLength": 2000},
            "budget": {"type": "integer", "minimum": 128, "maximum": 32000},
            "focus": {"type": "array", "items": {"type": "string"}, "maxItems": 16},
        },
        "additionalProperties": False,
    },
}


def _call(root: Path, base: str, exclude: tuple[str, ...], args: dict) -> str:
    if not isinstance(args, dict) or set(args) - {"query", "focus", "budget"}:
        raise InputError("Expected query, budget or focus.")
    query, budget, paths = args.get("query", ""), args.get("budget", 4096), args.get("focus", [])
    if (
        not isinstance(query, str)
        or len(query) > 2000
        or type(budget) is not int
        or not 128 <= budget <= 32000
    ):
        raise InputError("Invalid query or budget.")
    if not isinstance(paths, list) or len(paths) > 16 or not all(isinstance(p, str) for p in paths):
        raise InputError("Focus must be an array of up to 16 repository-relative paths.")
    ws = read_workspace(root, base=base, exclude=exclude, focus=tuple(paths))
    return build(ws, query=query, budget=budget, focus=tuple(paths)).markdown


def serve(root: Path, base: str, exclude: tuple[str, ...]) -> None:
    ready = False
    initialized = False
    for raw in sys.stdin.buffer:
        req_id = None
        try:
            msg = json.loads(raw)
            if (
                not isinstance(msg, dict)
                or msg.get("jsonrpc") != "2.0"
                or not isinstance(msg.get("method"), str)
            ):
                raise ValueError
            req_id = msg.get("id")
            method = msg["method"]
            params = msg.get("params", {})
            if "id" not in msg:
                if method == "notifications/initialized" and initialized:
                    ready = True
                continue
            if not isinstance(params, dict):
                response = {"error": {"code": -32602, "message": "Invalid params"}}
            elif method == "initialize":
                initialized, ready = True, False
                response = {
                    "result": {
                        "protocolVersion": VERSION,
                        "capabilities": {"tools": {"listChanged": False}},
                        "serverInfo": {"name": "hunkloom", "version": __version__},
                    }
                }
            elif method == "ping":
                response = {"result": {}}
            elif not ready:
                response = {"error": {"code": -32002, "message": "Initialize the server first"}}
            elif method == "tools/list":
                response = {"result": {"tools": [TOOL]}}
            elif method == "tools/call" and params.get("name") == TOOL["name"]:
                try:
                    text = _call(root, base, exclude, params.get("arguments", {}))
                    failed = False
                except (InputError, OSError) as exc:
                    text, failed = str(exc), True
                response = {
                    "result": {"isError": failed, "content": [{"type": "text", "text": text}]}
                }
            elif method == "tools/call":
                response = {"error": {"code": -32602, "message": "Unknown tool"}}
            else:
                response = {"error": {"code": -32601, "message": "Method not found"}}
        except (json.JSONDecodeError, UnicodeError):
            response = {"error": {"code": -32700, "message": "Parse error"}}
        except (ValueError, RecursionError):
            response = {"error": {"code": -32600, "message": "Invalid request"}}
        print(json.dumps({"jsonrpc": "2.0", "id": req_id, **response}), flush=True)
