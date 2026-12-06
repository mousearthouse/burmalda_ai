import json
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
import logging
from gateway.storage import GatewayStatsStore
from pathlib import Path
from tokenizers import Tokenizer
import time

logger = logging.getLogger("burmalda.gateway")

tokenizer_path = (
    Path(__file__).resolve().parent.parent / "tokenizer.json"
)


class LLMClient:
    def __init__(
        self,
        model: str = "qwen3.5:4b",
        base_url: str = "http://localhost:11434",
        token_budget: int = 30000,
        model_routes: dict[str, str] | None = None,
        max_completion_tokens: int = 2048,
        context_window_tokens: int = 8192,
        context_safety_margin: int = 256,
        stats_store: GatewayStatsStore | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.token_budget = token_budget

        if model_routes is None:
            model_routes = {
                "default": model,
            }

        if not isinstance(model_routes, dict):
            raise TypeError("model_routes must be a dictionary")

        if not model_routes:
            raise ValueError("model_routes cannot be empty")

        if "default" not in model_routes:
            raise ValueError("model_routes must contain a 'default' route")

        for route_name, model_name in model_routes.items():
            if not isinstance(route_name, str) or not route_name.strip():
                raise ValueError("Route names must be non-empty strings")

            if not isinstance(model_name, str) or not model_name.strip():
                raise ValueError(
                    f"Model name for route '{route_name}' must be a non-empty string"
                )

        self.model_routes = model_routes.copy()
        self.default_route = "default"

        self.stats = {
            "requests": 0,
            "successful_requests": 0,
            "errors": 0,
            "rejected_requests": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        }

        self.last_request_stats = {}
        self.max_completion_tokens = max_completion_tokens
        self.context_window_tokens = context_window_tokens
        self.context_safety_margin = context_safety_margin
        self.stats_store = stats_store or GatewayStatsStore()
        self.tokenizer = Tokenizer.from_file(str(tokenizer_path))

    def estimate_prompt_tokens(self, messages: list[dict]) -> int:
        text = json.dumps(messages, ensure_ascii=False)
        encoding = self.tokenizer.encode(text)
        return len(encoding.ids)

    def estimate_request_tokens(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
    ) -> int:
        """
        Оценивает количество токенов во всём запросе:
        сообщения + описания инструментов.
        """

        request_data = {
            "messages": messages,
        }

        if tools:
            request_data["tools"] = tools

        text = json.dumps(request_data, ensure_ascii=False)
        encoding = self.tokenizer.encode(text)

        return len(encoding.ids)

    def calculate_completion_limit(
        self,
        estimated_prompt_tokens: int,
        remaining_budget: int,
    ) -> int:
        """
        Вычисляет максимальное количество токенов для ответа,
        учитывая лимит контекста и общий бюджет.
        """
        available_context = (
            self.context_window_tokens
            - estimated_prompt_tokens
            - self.context_safety_margin
        )

        available_budget = remaining_budget - estimated_prompt_tokens

        return max(
            0,
            min(
                self.max_completion_tokens,
                available_context,
                available_budget,
            ),
        )

    def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        route: str | None = None,
        request_budget: int | None = None,
    ):
        start_time = time.perf_counter()
        self.stats["requests"] += 1
        route = route or self.default_route

        logger.info(
            "Отправка запроса в Ollama | model=%s | messages=%d | tools=%d",
            self.model_routes.get(route, "unknown"),
            len(messages),
            len(tools or [])
        )
        logger.info("Ожидаем ответ от модели...")

        if route not in self.model_routes:
            raise ValueError(f"Unknown model route: {route}")

        selected_model = self.model_routes[route]

        global_remaining_budget = (
            self.token_budget - self.stats["total_tokens"]
        )

        if request_budget is not None:
            if isinstance(request_budget, bool) or not isinstance(request_budget, int):
                raise TypeError("request_budget must be an integer")

            if request_budget < 0:
                raise ValueError("request_budget cannot be negative")

            remaining_budget = min(
                global_remaining_budget,
                request_budget,
            )
        else:
            remaining_budget = global_remaining_budget

        if remaining_budget <= 0:
            self.stats["rejected_requests"] += 1
            self.stats_store.record_request(
                route=route,
                model=selected_model,
                status="rejected",
                error="Token budget exceeded",
            )
            logger.warning(
                json.dumps(
                    {
                        "event": "llm_request_rejected",
                        "reason": "token_budget_exceeded",
                        "total_tokens": self.stats["total_tokens"],
                        "token_budget": self.token_budget,
                    },
                    ensure_ascii=False,
                )
            )
            raise RuntimeError("LLM token budget exceeded")

        estimated_prompt_tokens = self.estimate_request_tokens(
            messages,
            tools,
        )
        if estimated_prompt_tokens >= remaining_budget:
            self.stats["rejected_requests"] += 1
            self.stats_store.record_request(
                route=route,
                model=selected_model,
                status="rejected",
                error="Token budget exceeded",
            )
            logger.warning(
                json.dumps(
                    {
                        "event": "llm_request_rejected",
                        "reason": "token_budget_exceeded",
                        "total_tokens": self.stats["total_tokens"],
                        "token_budget": self.token_budget,
                    },
                    ensure_ascii=False,
                )
            )
            raise RuntimeError(
                "Not enough token budget for prompt: "
                f"estimated {estimated_prompt_tokens}, "
                f"remaining {remaining_budget}"
            )

        completion_limit = self.calculate_completion_limit(
            estimated_prompt_tokens,
            remaining_budget,
        )

        if completion_limit <= 0:
            self.stats["rejected_requests"] += 1
            logger.warning(
                "LLM request rejected: context window exceeded",
                extra={
                    "estimated_prompt_tokens": estimated_prompt_tokens,
                    "context_window_tokens": self.context_window_tokens,
                    "context_safety_margin": self.context_safety_margin,
                },
            )
            raise RuntimeError(
                "Not enough context window for completion: "
                f"estimated prompt {estimated_prompt_tokens}, "
                f"context window {self.context_window_tokens}, "
                f"safety margin {self.context_safety_margin}"
            )

        payload = {
            "model": selected_model,
            "messages": messages,
            "stream": False,
            "think": False,
            "options": {
                "num_predict": completion_limit,
                "num_ctx": self.context_window_tokens,
            },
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
            with urlopen(request, timeout=300) as response:
                result = json.loads(response.read().decode("utf-8"))

            prompt_tokens = result.get("prompt_eval_count", 0)
            completion_tokens = result.get("eval_count", 0)

            self.last_request_stats = {
                "model": selected_model,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": prompt_tokens + completion_tokens,
                "total_duration": result.get("total_duration", 0),
                "load_duration": result.get("load_duration", 0),
                "eval_duration": result.get("eval_duration", 0),
            }

            self.stats_store.record_request(
                route=route,
                model=selected_model,
                status="success",
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens,
            )

            self.stats["successful_requests"] += 1
            self.stats["prompt_tokens"] += prompt_tokens
            self.stats["completion_tokens"] += completion_tokens
            self.stats["total_tokens"] += prompt_tokens + completion_tokens

            logger.info(
                json.dumps(
                    {
                        "event": "llm_request_completed",
                        **self.last_request_stats,
                    },
                    ensure_ascii=False,
                )
            )

            elapsed = time.perf_counter() - start_time

            logger.info(
                "Ollama ответила за %.2f сек. | prompt_tokens=%s | completion_tokens=%s",
                elapsed,
                result.get("prompt_eval_count", "?"),
                result.get("eval_count", "?")
            )

            return result["message"]

        except HTTPError as error:
            self.stats["errors"] += 1

            details = error.read().decode("utf-8", errors="replace")

            logger.error(
                json.dumps(
                    {
                        "event": "llm_request_failed",
                        "model": selected_model,
                        "error": str(error),
                    },
                    ensure_ascii=False,
                )
            )

            self.stats_store.record_request(
                route=route,
                model=selected_model,
                status="error",
                error=f"HTTP {error.code}: {details}",
            )

            raise RuntimeError(
                f"Ollama HTTP error {error.code}: {details}"
            ) from error

        except URLError as error:
            self.stats["errors"] += 1

            logger.error(
                json.dumps(
                    {
                        "event": "llm_connection_failed",
                        "model": selected_model,
                        "error": str(error.reason),
                    },
                    ensure_ascii=False,
                )
            )

            self.stats_store.record_request(
                route=route,
                model=selected_model,
                status="error",
                error=str(error.reason),
            )

            raise RuntimeError(
                f"Cannot connect to Ollama: {error.reason}"
            ) from error

    def get_stats(self) -> dict:
        return self.stats.copy()

    def get_last_request_stats(self) -> dict:
        return self.last_request_stats.copy()

    def reset_stats(self):
        self.stats = {
            "requests": 0,
            "successful_requests": 0,
            "errors": 0,
            "rejected_requests": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        }

        self.last_request_stats = {}