from tools.registry import ToolRegistry


def dummy_tool(city: str):
    return {"city": city}


registry = ToolRegistry()

registry.register(
    name="get_weather",
    description="Get weather",
    parameters={
        "type": "object",
        "properties": {
            "city": {"type": "string"}
        },
        "required": ["city"],
        "additionalProperties": False,
    },
    function=dummy_tool,
)


# Корректный вызов
print(registry.execute("get_weather", {"city": "Москва"}))


# Отсутствует обязательный аргумент
try:
    registry.execute("get_weather", {})
except ValueError as error:
    print("Expected error:", error)


# Неверный тип
try:
    registry.execute("get_weather", {"city": 123})
except ValueError as error:
    print("Expected error:", error)


# Неизвестный аргумент
try:
    registry.execute(
        "get_weather",
        {"city": "Москва", "admin": True}
    )
except ValueError as error:
    print("Expected error:", error)
