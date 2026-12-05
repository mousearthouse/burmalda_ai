from gateway.client import LLMClient
from tools.registry import ToolRegistry
from tools.weather import get_weather
from tools.github import get_github_repository
from tools.filesystem import list_directory
from tools.filesystem import read_file
from tools.filesystem import write_file
from tools.skills import list_skills, load_skill
from core.agent import Agent
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)


def main():
    client = LLMClient(
        model_routes={
            "default": "qwen3.5:4b",
            "fast": "qwen3.5:4b",
        }
    )
    registry = ToolRegistry()

    registry.register(
        name="get_weather",
        description="Получить текущую погоду в указанном городе",
        parameters={
            "type": "object",
            "properties": {
                "city": {
                    "type": "string",
                    "description": "Название города"
                }
            },
            "required": ["city"]
        },
        function=get_weather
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

    agent = Agent(
        client=client,
        registry=registry,
        model_route="default",
    )

    while True:
        user_input = input("\nТы: ")

        if user_input.lower() in ("exit", "quit", "выход"):
            break

        try:
            response = agent.run(user_input)
            print(f"\nБурмалда: {response}")

        except Exception as error:
            print(f"\nОшибка: {error}")


if __name__ == "__main__":
    main()
