"""Демонстрационный MCP-сервер с одним инструментом echo."""

import json
import sys


def handle_request(method: str, params: dict) -> dict:
    if method == "initialize":
        return {"result": {
            "protocolVersion": "2025-11-25",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "burmalda-echo", "version": "0.1.0"},
        }}
    if method == "ping":
        return {"result": {}}
    if method == "tools/list":
        return {"result": {"tools": [{
            "name": "echo",
            "description": "Вернуть текст через демонстрационный MCP-сервер.",
            "inputSchema": {
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
            },
        }]}}
    if method == "tools/call":
        text = params.get("arguments", {}).get("text")
        if params.get("name") != "echo" or not isinstance(text, str):
            return {"error": {"code": -32602, "message": "Ожидается echo с полем text"}}
        return {"result": {"content": [{"type": "text", "text": f"MCP echo: {text}"}]}}

    return {"error": {"code": -32601, "message": "Method not found"}}


def main():
    for line in sys.stdin.buffer:
        message = json.loads(line)
        if "id" not in message:
            continue
        reply = {
            "jsonrpc": "2.0",
            "id": message["id"],
            **handle_request(message["method"], message.get("params", {})),
        }
        sys.stdout.buffer.write(json.dumps(reply, ensure_ascii=False).encode("utf-8") + b"\n")
        sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
