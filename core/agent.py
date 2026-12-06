import json
import re
from datetime import date, timedelta

from gateway.client import LLMClient
from tools.registry import ToolRegistry
from core.instructions import load_instructions
from tools.tsu_schedule import resolve_next_weekday_hint


class Agent:
    def __init__(
        self,
        client: LLMClient,
        registry: ToolRegistry,
        max_iterations: int = 10,
        #conversation_budget: int = 12000,
        compaction_threshold: float = 0.75,
        recent_messages_to_keep: int = 6,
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
        #self.conversation_budget = conversation_budget
        #self.conversation_tokens = 0
        self.compaction_threshold = compaction_threshold
        self.recent_messages_to_keep = recent_messages_to_keep

        self.messages = [
            {
                "role": "system",
                "content": system_prompt,
            }
        ]

    def _group_messages_into_turns(self, messages: list[dict]) -> list[dict]:
        """
        Разбивает историю на завершённые и незавершённые ходы.

        Один ход начинается с user и заканчивается assistant,
        который не запрашивает инструменты.
        """
        turns = []
        current_turn = []

        for message in messages[1:]:
            if message.get("role") == "user" and current_turn:
                turns.append({
                    "messages": current_turn,
                    "complete": False,
                })
                current_turn = []

            current_turn.append(message)

            if (
                message.get("role") == "assistant"
                and not message.get("tool_calls")
            ):
                turns.append({
                    "messages": current_turn,
                    "complete": True,
                })
                current_turn = []

        if current_turn:
            turns.append({
                "messages": current_turn,
                "complete": False,
            })

        return turns

    def compact_history(self):
        """
        Сжимает старую часть истории, сохраняя системный промпт
        и последние сообщения.
        """
        turns = self._group_messages_into_turns(self.messages)

        complete_turns = [
            turn for turn in turns if turn["complete"]
        ]

        incomplete_turns = [
            turn for turn in turns if not turn["complete"]
        ]

        # Незавершённые ходы нельзя сжимать.
        # Например, пользователь уже задал новый вопрос,
        # но модель ещё не ответила.
        recent_turns = list(incomplete_turns)

        recent_message_count = sum(
            len(turn["messages"]) for turn in recent_turns
        )

        # Сохраняем последние сообщения целыми ходами.
        for turn in reversed(complete_turns):
            if recent_message_count >= self.recent_messages_to_keep:
                break

            recent_turns.insert(0, turn)
            recent_message_count += len(turn["messages"])

        recent_turn_ids = {
            id(turn) for turn in recent_turns
        }

        old_turns = [
            turn for turn in complete_turns
            if id(turn) not in recent_turn_ids
        ]

        if not old_turns:
            return False

        old_messages = [
            message
            for turn in old_turns
            for message in turn["messages"]
        ]

        history_text = json.dumps(
            old_messages,
            ensure_ascii=False,
            default=str,
        )

        summary_messages = [
            {
                "role": "system",
                "content": (
                    "Ты создаёшь краткие сводки истории диалога "
                    "для ИИ-ассистента. Сохраняй важные факты, "
                    "предпочтения пользователя, ограничения, "
                    "принятые решения, результаты инструментов, "
                    "текущие задачи и нерешённые вопросы. "
                    "Не придумывай информацию. "
                    "Не теряй важные детали. "
                    "Пиши структурированно и кратко."
                ),
            },
            {
                "role": "user",
                "content": (
                    "Составь сводку следующей истории диалога:\n\n"
                    + history_text
                ),
            },
        ]

        summary_response = self.client.chat(
            messages=summary_messages,
            route=self.model_route,
        )

        summary = summary_response.get("content", "").strip()

        if not summary:
            raise RuntimeError("LLM returned an empty conversation summary")

        recent_messages = [
            message
            for turn in recent_turns
            for message in turn["messages"]
        ]

        self.messages = [
            self.messages[0],
            {
                "role": "system",
                "content": (
                    "Сводка предыдущей части диалога. "
                    "Используй её как контекст:\n\n"
                    + summary
                ),
            },
            *recent_messages,
        ]

        return True

    def _should_compact_history(self, tools: list[dict]) -> bool:
        estimated_tokens = self.client.estimate_request_tokens(
            self.messages,
            tools,
        )

        threshold_tokens = int(
            self.client.context_window_tokens
            * self.compaction_threshold
        )

        return estimated_tokens >= threshold_tokens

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

            if self._should_compact_history(definitions):
                print("[Agent] Context threshold reached. Compacting history...")

                if not self.compact_history():
                    raise RuntimeError(
                        "Context limit is approaching, but history cannot be compacted"
                    )

                print("[Agent] History compacted.")
            
            # если слишком большая история и не получается ее сжать, агент выбросит ошибку
            if self._should_compact_history(definitions):
                raise RuntimeError(
                    "Context limit is still exceeded after history compaction"
                )

            # if self.conversation_tokens >= self.conversation_budget:
            #     raise RuntimeError(
            #         "Conversation token budget exceeded: "
            #         f"{self.conversation_tokens}/"
            #         f"{self.conversation_budget}"
            #     )

            # remaining_conversation_budget = (
            #     self.conversation_budget - self.conversation_tokens
            # )

            response = self.client.chat(
                messages=self.messages,
                tools=definitions,
                route=self.model_route,
            )

            request_stats = self.client.get_last_request_stats()

            # self.conversation_tokens += request_stats.get(
            #     "total_tokens", 0
            # )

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

        raise RuntimeError(
            f"Agent exceeded {self.max_iterations} iterations"
        )

    def reset(self):
        """Начать новый диалог."""
        self.messages = [
            self.messages[0]
        ]

        self.conversation_tokens = 0
