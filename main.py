import argparse
import logging
from contextlib import ExitStack
from functools import partial
from pathlib import Path
from dotenv import load_dotenv
import sys

from gateway.client import LLMClient
from tools.registry import ToolRegistry
from tools.weather import get_weather
from tools.github import get_github_repository
from tools.calendar import (
    create_calendar_event,
    delete_calendar_event,
    list_calendar_events,
)
from tools.tsu_schedule import (
    find_tsu_group,
    find_tsu_groups,
    get_tsu_faculties,
    get_tsu_groups,
    get_tsu_schedule,
)
from tools.reminders import (
    ReminderScheduler,
    create_reminder,
    delete_reminder,
    list_reminders,
)
from tools.filesystem import list_directory
from tools.filesystem import read_file
from tools.filesystem import write_file
from tools.skills import list_skills, load_skill
from core.agent import Agent
from core.state import list_interface_tasks
from core.mcp_client import McpError, register_mcp_tools
from tools.web_search import search_web
from tools.marketplaces import search_marketplaces
from core.state import SharedState, list_interface_tasks
from tools.shell import run_command

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("burmalda.log", encoding="utf-8")
    ]
)

logger = logging.getLogger("burmalda")

load_dotenv()


def build_agent(
    mcp_config: Path | None = None,
    owner_id: str = "local",
    conversation_id: str = "personal",
    interface_source: str = "cli",
    state_store: SharedState | None = None,
    allow_file_edits: bool = True,
):
    state_store = state_store or SharedState()
    client = LLMClient(
        model_routes={
            "default": "qwen3.5:4b",
            "fast": "qwen3.5:4b",
        }
    )
    registry = ToolRegistry()

    registry.register(
        name="get_weather",
        description=(
             "Получить текущую погоду и прогноз на три дня. "
            "Если пользователь не указал город, используй город "
            "по умолчанию — Томск. Если город указан, используй его."
        ),
        parameters={
            "type": "object",
            "properties": {
                "city": {
                    "type": "string",
                    "description":  "Город. Если не указан, используется Томск."
                }
            },
            "required": ["city"],
            "additionalProperties": False,
        },
        function=get_weather,
    )

    registry.register(
        name="get_github_repository",
        description="Получить информацию о публичном репозитории GitHub.",
        parameters={
            "type": "object",
            "properties": {
                "owner": {"type": "string", "description": "Владелец репозитория"},
                "repository": {"type": "string", "description": "Название репозитория"},
            },
            "required": ["owner", "repository"],
            "additionalProperties": False,
        },
        function=get_github_repository,
    )

    registry.register(
        name="create_reminder",
        description="Создать напоминание. remind_at укажи в формате ISO 8601, например 2026-12-06T18:30:00.",
        parameters={
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Текст напоминания"},
                "remind_at": {"type": "string", "description": "Дата и время в ISO 8601"},
            },
            "required": ["text", "remind_at"],
            "additionalProperties": False,
        },
        function=create_reminder,
    )

    registry.register(
        name="list_reminders",
        description="Показать все активные напоминания пользователя.",
        parameters={
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
        function=list_reminders,
    )

    registry.register(
        name="delete_reminder",
        description="Удалить активное напоминание по его числовому id.",
        parameters={
            "type": "object",
            "properties": {
                "reminder_id": {"type": "integer", "description": "Id напоминания"},
            },
            "required": ["reminder_id"],
            "additionalProperties": False,
        },
        function=delete_reminder,
    )

    registry.register(
        name="list_interface_tasks",
        description="Show requests shared between the CLI and Telegram interface.",
        parameters={
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Maximum number of requests"},
            },
            "required": [],
            "additionalProperties": False,
        },
        function=list_interface_tasks,
    )

    registry.register(
        name="create_calendar_event",
        description="Создать событие личного календаря с началом и концом в ISO 8601.",
        parameters={
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Название события"},
                "start_at": {"type": "string", "description": "Начало в ISO 8601"},
                "end_at": {"type": "string", "description": "Конец в ISO 8601"},
                "description": {"type": "string", "description": "Дополнительное описание"},
            },
            "required": ["title", "start_at", "end_at"],
            "additionalProperties": False,
        },
        function=create_calendar_event,
    )

    registry.register(
        name="list_calendar_events",
        description="Показать события личного календаря, при необходимости за конкретную дату YYYY-MM-DD.",
        parameters={
            "type": "object",
            "properties": {
                "date": {"type": "string", "description": "Дата YYYY-MM-DD"},
            },
            "required": [],
            "additionalProperties": False,
        },
        function=list_calendar_events,
    )

    registry.register(
        name="delete_calendar_event",
        description="Удалить событие личного календаря. Используй event_id; reminder_id принимается как совместимый алиас.",
        parameters={
            "type": "object",
            "properties": {
                "event_id": {"type": "integer", "description": "Id события"},
                "reminder_id": {"type": "integer", "description": "Совместимый алиас для Id события"},
            },
            "required": [],
            "additionalProperties": False,
        },
        function=delete_calendar_event,
    )

    registry.register(
        name="get_tsu_schedule",
        description="Прочитать расписание выбранной группы ТГУ максимум на 3 дня. Сначала получи группу через get_tsu_groups, затем передай её id.",
        parameters={
            "type": "object",
            "properties": {
                "group_id": {"type": "string", "description": "Id группы из get_tsu_groups"},
                "date_from": {"type": "string", "description": "Начальная дата YYYY-MM-DD"},
                "date_to": {"type": "string", "description": "Конечная дата YYYY-MM-DD"},
            },
            "required": ["group_id"],
            "additionalProperties": False,
        },
        function=get_tsu_schedule,
    )

    registry.register(
        name="find_tsu_groups",
        description="Найти группу ТГУ по точному номеру без указания факультета, например 042402.",
        parameters={
            "type": "object",
            "properties": {
                "group_name": {"type": "string", "description": "Точный номер группы"},
            },
            "required": ["group_name"],
            "additionalProperties": False,
        },
        function=find_tsu_groups,
    )

    registry.register(
        name="find_tsu_group",
        description="Найти группу ТГУ по факультету, курсу и номеру группы. Год в номере группы означает год поступления: в 2026 году 4 курс обычно имеет код 23. Например: Высшая ИТ школа, 4 курс, 1 группа.",
        parameters={
            "type": "object",
            "properties": {
                "faculty_name": {"type": "string", "description": "Название факультета или школы"},
                "course": {"type": "integer", "description": "Номер курса"},
                "group_number": {"type": "integer", "description": "Номер группы на курсе"},
            },
            "required": ["faculty_name", "course", "group_number"],
            "additionalProperties": False,
        },
        function=find_tsu_group,
    )

    registry.register(
        name="get_tsu_faculties",
        description="Показать факультеты ТГУ. Передай query для поиска конкретного факультета, например мехмат.",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Часть названия факультета"},
            },
            "required": [],
            "additionalProperties": False,
        },
        function=get_tsu_faculties,
    )

    registry.register(
        name="get_tsu_groups",
        description="Показать группы факультета ТГУ. Можно передать название факультета, например мехмат, или его id.",
        parameters={
            "type": "object",
            "properties": {
                "faculty_name": {"type": "string", "description": "Название или часть названия факультета"},
                "faculty_id": {"type": "string", "description": "Id факультета из get_tsu_faculties"},
            },
            "required": [],
            "additionalProperties": False,
        },
        function=get_tsu_groups,
    )

    registry.register(
        name="list_directory",
        description="Показать содержимое каталога внутри рабочей директории. По умолчанию показывает корень workspace.",
        parameters={
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Относительный путь к каталогу внутри workspace. По умолчанию '.'"
                }
            },
            "required": [],
            "additionalProperties": False
        },
        function=list_directory
    )

    registry.register(
        name="read_file",
        description="Прочитать содержимое текстового файла внутри рабочей директории.",
        parameters={
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Относительный путь к файлу внутри workspace."
                }
            },
            "required": ["path"],
            "additionalProperties": False
        },
        function=read_file
    )

    registry.register(
        name="write_file",
        description="Создать новый текстовый файл внутри workspace. Если файл уже существует, операция будет отклонена. Для изменения существующего файла требуется отдельное подтверждение пользователя.",
        parameters={
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Относительный путь к файлу внутри workspace."
                },
                "content": {
                    "type": "string",
                    "description": "Текст, который нужно записать в файл."
                }
            },
            "required": ["path", "content"],
            "additionalProperties": False
        },
        function=write_file
    )

    if allow_file_edits:
        registry.register(
            name="propose_file_edit",
            description=(
                "Подготовить правку существующего текстового файла. Сначала прочитай "
                "файл и передай точный фрагмент, который встречается один раз. "
                "Инструмент покажет разницу и запросит подтверждение пользователя."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Путь к файлу внутри workspace"},
                    "old_text": {"type": "string", "description": "Точный исходный фрагмент"},
                    "new_text": {"type": "string", "description": "Текст на замену"},
                },
                "required": ["path", "old_text", "new_text"],
                "additionalProperties": False,
            },
            function=partial(state_store.propose_file_edit, owner_id, conversation_id),
        )

    registry.register(
        name="list_skills",
        description="Показать список доступных навыков Бурмалды и их краткие описания.",
        parameters={
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False
        },
        function=list_skills
    )

    registry.register(
        name="load_skill",
        description="Загрузить полные инструкции конкретного навыка по его имени. Сначала используй list_skills, чтобы узнать доступные навыки.",
        parameters={
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Имя навыка, который нужно загрузить."
                }
            },
            "required": ["name"],
            "additionalProperties": False
        },
        function=load_skill
    )

    registry.register(
        name="search_web",
        description=(
            "Искать информацию в интернете по запросу пользователя. "
            "Возвращает заголовки, ссылки и краткие описания найденных "
            "страниц. Используй этот инструмент, когда пользователю "
            "нужна актуальная информация или поиск в интернете."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Поисковый запрос"
                },
                "max_results": {
                    "type": "integer",
                    "description": "Количество результатов от 1 до 10"
                }
            },
            "required": ["query"],
            "additionalProperties": False
        },
        function=search_web
    )
    
    registry.register(
        name="search_marketplaces",
        description=(
            "Найти и сравнить товары на AliExpress, Сима-ленде, Wildberries и Ozon. "
            "Данные Wildberries и Ozon поступают через BHAPI при наличии ключей. "
            "Возвращает ссылки, цены выдачи и рублёвый эквивалент по курсу ЦБ. "
            "Если один каталог недоступен, сообщи об этом. "
            "Применяй инструмент для запросов о товарах и их стоимости."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Название товара и нужные характеристики"},
                "max_price_rub": {"type": "integer", "description": "Максимальный бюджет в рублях"},
                "marketplaces": {
                    "type": "array",
                    "items": {"type": "string", "enum": ["AliExpress", "Сима-ленд", "Wildberries", "Ozon"]},
                    "description": "Площадки, которые назвал пользователь. По умолчанию доступны все настроенные.",
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        function=search_marketplaces,
    )

    registry.register(
        name="run_command",
        description=(
            "Выполнить системную команду через PowerShell 7 на Windows "
            "или Bash на Linux/macOS. "
            "По умолчанию команда выполняется из корневой директории проекта. "
            "Можно указать другую рабочую директорию внутри проекта. "
            "Максимальное время выполнения — 120 секунд. "
            "Не запускай разрушительные или системные команды."
        ),
        parameters={
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "Команда для выполнения в терминале."
                },
                "cwd": {
                    "type": "string",
                    "description": (
                        "Рабочая директория внутри проекта. "
                        "Например: frontend или tools. "
                        "Если не указана, используется корень проекта."
                    )
                },
                "timeout_seconds": {
                    "type": "integer",
                    "description": "Время ожидания в секундах, от 1 до 120."
                }
            },
            "required": ["command"],
            "additionalProperties": False
        },
        function=run_command
    )

    stack = ExitStack()
    if mcp_config is not None:
        register_mcp_tools(registry, mcp_config, stack)

    agent = Agent(
        client=client,
        registry=registry,
        model_route="default",
        owner_id=owner_id,
        conversation_id=conversation_id,
        interface_source=interface_source,
        state_store=state_store,
        allow_file_edits=allow_file_edits,
    )
    return agent, stack


def main(mcp_config: Path | None = None):
    agent, stack = build_agent(mcp_config)
    with stack:
        scheduler = ReminderScheduler(
            lambda reminder: print(
                f"\n\n[Бурмалда] Напоминание: {reminder['text']}"
            )
        )
        scheduler.start()
        stack.callback(scheduler.stop)
        run_cli(agent)


def run_cli(agent: Agent):
    while True:
        try:
            user_input = input("\nТы: ")
        except (EOFError, KeyboardInterrupt):
            return

        if user_input.lower() in ("exit", "quit", "выход"):
            return

        try:
            response = agent.run(user_input)
            print(f"\nБурмалда: {response}")

        except Exception as error:
            print(f"\nОшибка: {error}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Бурмалда")
    parser.add_argument("--mcp-config", type=Path, help="Путь к конфигурации MCP-серверов")
    options = parser.parse_args()
    try:
        main(options.mcp_config)
    except (McpError, OSError, ValueError) as error:
        parser.exit(1, f"Бурмалда: {error}\n")
