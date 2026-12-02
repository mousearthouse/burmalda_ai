import json

from gateway.client import LLMClient
from tools.registry import ToolRegistry


class Agent:
    def __init__(
        self,
        client: LLMClient,
        registry: ToolRegistry,
        max_iterations: int = 10,
        system_prompt: str = "Ты — Бурмалда, персональный ИИ-ассистент. Отвечай на языке пользователя. Используй инструменты, когда они необходимы.",
    ):
        self.client = client
        self.registry = registry
        self.max_iterations = max_iterations

        # История текущего диалога
        self.messages = [
            {
                "role": "system",
                "content": system_prompt,
            }
        ]

    def run(self, user_message: str) -> str:
        # Добавляем новое сообщение в существующую историю
        self.messages.append({
            "role": "user",
            "content": user_message,
        })

        definitions = self.registry.get_definitions()

        for iteration in range(self.max_iterations):
            print(f"\n[Agent] Iteration {iteration + 1}")

            response = self.client.chat(
                messages=self.messages,
                tools=definitions,
            )

            # Сохраняем полный ответ модели, включая tool_calls
            self.messages.append(response)

            tool_calls = response.get("tool_calls") or []

            # Если модель не запросила инструменты — завершаем ответ
            if not tool_calls:
                return response.get("content", "")

            # Обрабатываем все вызовы инструментов
            for call in tool_calls:
                function = call["function"]
                name = function["name"]
                arguments = function["arguments"]

                print(f"[Agent] Calling tool: {name}")
                print(f"[Agent] Arguments: {arguments}")

                try:
                    result = self.registry.execute(name, arguments)

                except Exception as error:
                    result = {
                        "error": str(error)
                    }

                # Передаём результат обратно в историю
                self.messages.append({
                    "role": "tool",
                    "tool_name": name,
                    "content": json.dumps(
                        result,
                        ensure_ascii=False,
                        default=str,
                    ),
                })

                print(f"[Agent] Tool result: {result}")

        raise RuntimeError(
            f"Agent exceeded {self.max_iterations} iterations"
        )

    def reset(self):
        """Начать новый диалог."""
        self.messages = [
            self.messages[0]
        ]
