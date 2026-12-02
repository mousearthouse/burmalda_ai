import json
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError


class LLMClient:
    def __init__(
        self,
        model: str = "qwen3.5:4b",
        base_url: str = "http://localhost:11434",
    ):
        self.model = model
        self.base_url = base_url.rstrip("/")

    def chat(self, messages: list[dict], tools: list[dict] | None = None):
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "think": False,
        }

        if tools:
            payload["tools"] = tools

        request = Request(
            url=f"{self.base_url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urlopen(request, timeout=120) as response:
                result = json.loads(response.read().decode("utf-8"))

            return result["message"]

        except HTTPError as error:
            details = error.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"Ollama HTTP error {error.code}: {details}"
            ) from error

        except URLError as error:
            raise RuntimeError(
                f"Cannot connect to Ollama: {error.reason}"
            ) from error
