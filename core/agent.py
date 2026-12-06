import json
import re
from datetime import date, timedelta

from gateway.client import LLMClient
from tools.registry import ToolRegistry
from core.instructions import load_instructions


WEEKDAYS = {
    "понедельник": 0,
    "вторник": 1,
    "среду": 2,
    "среда": 2,
    "четверг": 3,
    "пятницу": 4,
    "пятница": 4,
    "субботу": 5,
    "суббота": 5,
    "воскресенье": 6,
}


def resolve_next_weekday_hint(user_message: str) -> str | None:
    message = user_message.casefold()
    weekday_pattern = "|".join(WEEKDAYS)
    match = re.search(
        rf"(?:следующ\w*\s+({weekday_pattern})|({weekday_pattern})\s+следующ)",
        message,
    )

    if not match:
        return None

    weekday_name = match.group(1) or match.group(2)
    today = date.today()
    days_until = (WEEKDAYS[weekday_name] - today.weekday()) % 7
    days_until = days_until or 7
    return (today + timedelta(days=days_until)).isoformat()


class Agent:
    def __init__(
        self,
        client: LLMClient,
        registry: ToolRegistry,
        max_iterations: int = 10,
        conversation_budget: int = 12000,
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
        self.system_prompt = system_prompt + """

            Правила работы с расписанием ТГУ:
            - Никогда не выбирай группу самостоятельно и не используй первую найденную группу.
            - Если пользователь не указал номер группы, задай уточняющий вопрос.
            - Если пользователь не указал дату, задай уточняющий вопрос.
            - Если пользователь указал номер группы, сначала используй find_tsu_groups, не спрашивай факультет.
            - Если пользователь указал факультет, курс и номер группы словами, используй find_tsu_group.
            - Для поиска групп используй get_tsu_groups напрямую по названию факультета.
            - Не запрашивай расписание больше чем на 3 дня без явного подтверждения пользователя.
            - Если пользователь назвал один день недели, запрашивай только этот день: date_from и date_to должны совпадать.
            - Не превращай «следующий понедельник» в диапазон и не добавляй соседние дни.
            - Для относительных дат используй текущую дату, указанную в системном контексте.
            - Если запрос слишком широкий, сначала объясни ограничение и попроси сузить запрос.
            - Если у слота расписания options_count больше 1, показывай варианты, а не называй их дублями.
            - В ответе о расписании используй только данные из тулзы: дату, время, предмет, тип, преподавателя, аудиторию, здание и группы.
            - Не выдумывай информацию о сессиях, домашних заданиях и учебном процессе.
            - Не выбирай вариант занятия за подгруппу пользователя; если вариантов несколько, явно перечисли их.
            """
        self.model_route = model_route
        self.conversation_budget = conversation_budget
        self.conversation_tokens = 0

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
