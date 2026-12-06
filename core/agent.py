import json
import re
from datetime import date, timedelta

from gateway.client import LLMClient
from tools.registry import ToolRegistry
from core.instructions import load_instructions
from tools.tsu_schedule import resolve_next_weekday_hint
from core.state import SharedState


class Agent:
    def __init__(
        self,
        client: LLMClient,
        registry: ToolRegistry,
        max_iterations: int = 10,
        conversation_budget: int = 12000,
        model_route: str = "default",
        workspace: str = ".",
        owner_id: str = "local",
        conversation_id: str = "personal",
        state_store: SharedState | None = None,
        interface_source: str = "cli",
        system_prompt: str = """
            Ты — Бурмалда, персональный ИИ-ассистент.
            Всегда отвечай пользователю только на русском языке.
            Используй английский только тогда, когда это необходимо.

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
            """,
        allow_file_edits: bool = False,
    ):
        self.client = client
        self.registry = registry
        self.max_iterations = max_iterations
        self.workspace = workspace
        self.system_prompt = system_prompt
        self.model_route = model_route
        self.conversation_budget = conversation_budget
        self.conversation_tokens = 0
        self.owner_id = owner_id
        self.conversation_id = conversation_id
        self.state_store = state_store or SharedState()
        self.interface_source = interface_source
        self.allow_file_edits = allow_file_edits

        self.messages = [
            {
                "role": "system",
                "content": system_prompt,
            }
        ]

    def run(self, user_message: str) -> str:
        persisted_messages = self.state_store.load_messages(
            self.owner_id,
            self.conversation_id,
        )
        self.messages = [self.messages[0], *persisted_messages]
        task_id = self.state_store.start_interface_task(
            self.owner_id,
            self.conversation_id,
            self.interface_source,
            user_message,
        )

        self.messages.append({
            "role": "user",
            "content": user_message,
        })

        decision = self._file_edit_decision(user_message)
        if decision is not None:
            self.messages.append({"role": "assistant", "content": decision})
            return self._finish_turn(task_id, decision)

        instructions = load_instructions(self.workspace)

        instruction_text = "\n\n".join(
            f"Инструкции из {item['path']}:\n{item['content']}"
            for item in instructions
        )

        self.messages[0]["content"] = (
            self.system_prompt
            + f"\n\nТекущая дата: {date.today().isoformat()}."
            + ("\n\n" + instruction_text if instruction_text else "")
        )

        resolved_weekday = resolve_next_weekday_hint(user_message)
        if resolved_weekday:
            self.messages[0]["content"] += (
                "\n\nДетерминированная подсказка даты: пользователь запросил "
                f"следующий день недели, используй только {resolved_weekday} "
                "для date_from и date_to."
            )

        definitions = self.registry.get_definitions()

        for iteration in range(self.max_iterations):
            print(f"\n[Agent] Iteration {iteration + 1}")

            if self.conversation_tokens >= self.conversation_budget:
                raise RuntimeError(
                    "Conversation token budget exceeded: "
                    f"{self.conversation_tokens}/"
                    f"{self.conversation_budget}"
                )

            remaining_conversation_budget = (
                self.conversation_budget - self.conversation_tokens
            )

            response = self.client.chat(
                messages=self.messages,
                tools=definitions,
                route=self.model_route,
                request_budget=remaining_conversation_budget,
            )

            request_stats = self.client.get_last_request_stats()

            self.conversation_tokens += request_stats.get(
                "total_tokens", 0
            )

            # Сохраняем полный ответ модели, включая tool_calls
            self.messages.append(response)

            tool_calls = response.get("tool_calls") or []

            # Если модель не запросила инструменты — завершаем ответ
            if not tool_calls:
                return self._finish_turn(task_id, response.get("content", ""))

            # Обрабатываем все вызовы инструментов
            proposals = []
            for call in tool_calls:
                function = call["function"]
                name = function["name"]
                arguments = function["arguments"]

                if isinstance(arguments, str):
                    arguments = json.loads(arguments)

                print(f"[Agent] Calling tool: {name}")
                print(f"[Agent] Arguments: {arguments}")

                try:
                    result = self.registry.execute(name, arguments)

                except Exception as error:
                    result = {
                        "error": str(error)
                    }

                if name == "propose_file_edit" and result.get("status") == "pending":
                    edit_id = result["edit_id"]
                    diff = result.pop("diff")
                    proposals.append(
                        f"Правка #{edit_id} для {result['path']} ждёт подтверждения.\n"
                        f"Подтвердить /approve_edit {edit_id}\n"
                        f"Отклонить /reject_edit {edit_id}\n\n{diff}"
                    )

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

                result_preview = json.dumps(
                    result,
                    ensure_ascii=False,
                    default=str,
                )
                if len(result_preview) > 1200:
                    result_preview = result_preview[:1200] + "... [truncated]"

                print(f"[Agent] Tool result: {result_preview}")

            if proposals:
                self.messages.append({"role": "assistant", "content": "Правки ждут подтверждения пользователя."})
                return self._finish_turn(task_id, "\n".join(proposals))

        raise RuntimeError(
            f"Agent exceeded {self.max_iterations} iterations"
        )

    def _finish_turn(self, task_id: int, response: str) -> str:
        self.state_store.save_messages(self.owner_id, self.conversation_id, self.messages[1:])
        self.state_store.finish_interface_task(task_id, response)
        return response

    def _file_edit_decision(self, user_message: str) -> str | None:
        parts = user_message.split()
        command = parts[0].partition("@")[0] if parts else ""
        if command not in ("/approve_edit", "/reject_edit"):
            return None
        if not self.allow_file_edits:
            return "Подтверждать правки можно из интерфейса владельца."
        if len(parts) != 2 or not re.fullmatch(r"[1-9][0-9]{0,17}", parts[1]):
            return f"Укажи номер правки после {command}"
        return self.state_store.resolve_file_edit(
            self.owner_id,
            self.conversation_id,
            int(parts[1]),
            approve=command == "/approve_edit",
        )

    def reset(self):
        """Начать новый диалог."""
        self.messages = [
            self.messages[0]
        ]

        self.state_store.clear_messages(
            self.owner_id,
            self.conversation_id,
        )

        self.conversation_tokens = 0
