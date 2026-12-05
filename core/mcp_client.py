import json
import re
import subprocess
from contextlib import ExitStack
from functools import partial
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from time import monotonic

from tools.registry import ToolRegistry


PROTOCOL_VERSION = "2025-11-25"
SUPPORTED_VERSIONS = {PROTOCOL_VERSION, "2025-06-18", "2025-03-26", "2024-11-05"}


class McpError(RuntimeError):
    pass


class StdioMcpClient:
    def __init__(self, command: list[str], cwd: Path, timeout: float = 30):
        self._process = subprocess.Popen(
            command,
            cwd=cwd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )
        self._replies: Queue[bytes | None] = Queue()
        self._next_id = 0
        self._timeout = timeout
        self._reader = Thread(target=self._read_stdout, daemon=True)
        self._reader.start()

    def _read_stdout(self):
        try:
            with self._process.stdout as stdout:
                for line in stdout:
                    self._replies.put(line)
        finally:
            self._replies.put(None)

    def _send(self, **message):
        data = json.dumps({"jsonrpc": "2.0", **message}, ensure_ascii=False)
        try:
            self._process.stdin.write(data.encode("utf-8") + b"\n")
            self._process.stdin.flush()
        except OSError as error:
            raise McpError("Не удалось отправить сообщение MCP-серверу") from error

    def _request(self, method: str, **params) -> dict:
        self._next_id += 1
        request_id = self._next_id
        self._send(id=request_id, method=method, params=params)
        deadline = monotonic() + self._timeout

        while True:
            try:
                line = self._replies.get(timeout=max(0, deadline - monotonic()))
            except Empty as error:
                raise McpError(f"MCP-сервер не ответил на {method}") from error

            if line is None:
                raise McpError(f"MCP-сервер завершился во время {method}")

            try:
                message = json.loads(line)
            except ValueError as error:
                raise McpError("MCP-сервер прислал некорректный JSON") from error

            if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
                raise McpError("MCP-сервер прислал некорректное сообщение JSON-RPC")

            if "method" in message:
                if "id" in message:
                    if message["method"] == "ping":
                        self._send(id=message["id"], result={})
                    else:
                        self._send(
                            id=message["id"],
                            error={"code": -32601, "message": "Method not found"},
                        )
            elif message.get("id") == request_id:
                if "error" in message:
                    raise McpError(f"{method}: {message['error']}")
                result = message.get("result")
                if not isinstance(result, dict):
                    raise McpError(f"MCP-сервер прислал некорректный результат {method}")
                return result

            if monotonic() >= deadline:
                raise McpError(f"MCP-сервер не ответил на {method}")

    def initialize(self) -> dict:
        reply = self._request(
            "initialize",
            protocolVersion=PROTOCOL_VERSION,
            capabilities={},
            clientInfo={"name": "burmalda", "version": "0.1.0"},
        )
        version = reply.get("protocolVersion")
        if version not in SUPPORTED_VERSIONS:
            raise McpError(f"Неподдерживаемая версия MCP: {version}")
        self._send(method="notifications/initialized")
        return reply["capabilities"]

    def list_tools(self):
        params = {}
        while True:
            page = self._request("tools/list", **params)
            yield from page["tools"]
            cursor = page.get("nextCursor")
            if not cursor:
                return
            params = {"cursor": cursor}

    def call_tool(self, name: str, /, **arguments) -> dict:
        return self._request("tools/call", name=name, arguments=arguments)

    def close(self):
        try:
            self._process.stdin.close()
        except OSError:
            pass
        try:
            self._process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()
        self._reader.join(timeout=1)


def register_mcp_tools(registry: ToolRegistry, config_path: Path, stack: ExitStack):
    config_path = config_path.resolve()
    config = json.loads(config_path.read_text(encoding="utf-8-sig"))
    servers = config.get("mcpServers") if isinstance(config, dict) else None
    if not isinstance(servers, dict):
        raise ValueError("Конфигурация MCP должна содержать объект mcpServers")

    for name, server in servers.items():
        if not isinstance(server, dict):
            raise ValueError(f"{name}: ожидался объект с настройками MCP-сервера")
        command = server.get("command")
        args = server.get("args", [])
        if not isinstance(command, str) or not command.strip():
            raise ValueError(f"{name}: укажи команду MCP-сервера в поле command")
        if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
            raise ValueError(f"{name}: поле args должно содержать список строк")

        try:
            client = StdioMcpClient([command, *args], cwd=config_path.parent)
            stack.callback(client.close)
            capabilities = client.initialize()
            if "tools" not in capabilities:
                continue

            for tool in client.list_tools():
                remote_name = tool["name"]
                base_name = re.sub(r"[^a-zA-Z0-9_-]", "_", f"mcp_{name}__{remote_name}")
                alias = base_name[:64]
                index = 2
                while alias in registry.tools:
                    suffix = f"_{index}"
                    alias = base_name[:64 - len(suffix)] + suffix
                    index += 1

                registry.register(
                    name=alias,
                    description=tool.get("description", remote_name),
                    parameters=tool["inputSchema"],
                    function=partial(client.call_tool, remote_name),
                    validate_arguments=False,
                )
        except (McpError, OSError, KeyError) as error:
            raise McpError(f"MCP-сервер {name}: {error}") from error
