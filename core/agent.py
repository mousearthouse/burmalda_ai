import json

from gateway.client import LLMClient
from tools.registry import ToolRegistry
from core.instructions import load_instructions


class Agent:
    def __init__(
        self,
        client: LLMClient,
        registry: ToolRegistry,
        max_iterations: int = 10,
        model_route: str = "default",
        workspace: str = ".",
        system_prompt: str = """
            Ты — Бурмалда, персональный ИИ-ассистент.
            Отвечай на языке пользователя.

            Правила работы с инструментами и навыками:

            1. Если пользователь спрашивает о доступных навыках,
            используй инструмент list_skills.

            2. Если для выполнения задачи подходит навык,
            сначала загрузи его с помощью load_skill.
            Затем следуй инструкциям из загруженного навыка.

            3. Не путай навыки и инструменты.
            Навык — это набор инструкций, а инструмент — функция,
            которую можно вызвать для выполнения действия.

            4. Не придумывай названия навыков.
            Используй имена, полученные через list_skills.
            """
    ):
        self.client = client
        self.registry = registry
        self.max_iterations = max_iterations
        self.workspace = workspace
        self.system_prompt = system_prompt
        self.model_route = model_route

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

        instructions = load_instructions(self.workspace)

        instruction_text = "\n\n".join(
            f"Инструкции из {item['path']}:\n{item['content']}"
            for item in instructions
        )

        self.messages[0]["content"] = (
            self.system_prompt
            + ("\n\n" + instruction_text if instruction_text else "")
        )

        definitions = self.registry.get_definitions()

        for iteration in range(self.max_iterations):
            print(f"\n[Agent] Iteration {iteration + 1}")

            response = self.client.chat(
                messages=self.messages,
                tools=definitions,
                route=self.model_route,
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
