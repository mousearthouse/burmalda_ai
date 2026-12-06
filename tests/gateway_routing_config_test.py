
from gateway.client import LLMClient


def expect_error(config, error_type, message):
    try:
        LLMClient(model_routes=config)
    except error_type as error:
        assert message in str(error), str(error)
        print(f"Expected error: {error}")
    else:
        raise AssertionError(
            f"Expected {error_type.__name__} for config: {config}"
        )


# Пустой словарь
expect_error(
    {},
    ValueError,
    "cannot be empty",
)

# Нет маршрута default
expect_error(
    {"fast": "qwen3.5:4b"},
    ValueError,
    "default",
)

# Пустое имя маршрута
expect_error(
    {"default": "qwen3.5:4b", "": "qwen3.5:4b"},
    ValueError,
    "Route names",
)

# Пустое имя модели
expect_error(
    {"default": ""},
    ValueError,
    "Model name",
)

# Неправильный тип конфигурации
expect_error(
    [],
    TypeError,
    "dictionary",
)

# Валидная конфигурация
client = LLMClient(
    model_routes={
        "default": "qwen3.5:4b",
        "fast": "qwen3.5:4b",
    }
)

assert client.default_route == "default"
assert client.model_routes["fast"] == "qwen3.5:4b"

print("Gateway routing config test passed")
