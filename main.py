from gateway.client import LLMClient
from tools.registry import ToolRegistry
from tools.weather import get_weather
from tools.filesystem import list_directory
from core.agent import Agent


def main():
    client = LLMClient()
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

    agent = Agent(
        client=client,
        registry=registry,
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
