from typing import Callable
import logging

logger = logging.getLogger("burmalda.tools")


class ToolRegistry:
    def __init__(self):
        self.tools: dict[str, dict] = {}

    def register(
        self,
        name: str,
        description: str,
        parameters: dict,
        function: Callable,
        *,
        validate_arguments: bool = True,
    ):
        if name in self.tools:
            raise ValueError(f"Tool already registered: {name}")

        self.tools[name] = {
            "description": description,
            "parameters": parameters,
            "function": function,
            "validate_arguments": validate_arguments,
        }

    def get_definitions(self) -> list[dict]:
        definitions = []

        for name, tool in self.tools.items():
            definitions.append({
                "type": "function",
                "function": {
                    "name": name,
                    "description": tool["description"],
                    "parameters": tool["parameters"],
                },
            })

        return definitions

    def _validate_arguments(self, schema: dict, arguments: dict):
        if schema.get("type") != "object":
            raise ValueError("Only object schemas are supported")

        properties = schema.get("properties", {})
        required = schema.get("required", [])

        # Проверяем обязательные аргументы
        for field in required:
            if field not in arguments:
                raise ValueError(
                    f"Missing required argument: {field}"
                )

        # Запрещаем неизвестные аргументы
        if schema.get("additionalProperties", False) is False:
            unknown = set(arguments) - set(properties)

            if unknown:
                raise ValueError(
                    f"Unknown arguments: {', '.join(unknown)}"
                )

        # Проверяем типы аргументов
        for field, value in arguments.items():
            if field not in properties:
                continue

            expected_type = properties[field].get("type")

            type_mapping = {
                "string": str,
                "integer": int,
                "number": (int, float),
                "boolean": bool,
                "object": dict,
                "array": list,
            }

            python_type = type_mapping.get(expected_type)

            if python_type is None:
                raise ValueError(
                    f"Unsupported schema type: {expected_type}"
                )

            # bool в Python является подклассом int
            if expected_type == "integer" and isinstance(value, bool):
                raise ValueError(
                    f"Argument '{field}' must be an integer"
                )

            if not isinstance(value, python_type):
                raise ValueError(
                    f"Argument '{field}' must be {expected_type}"
                )

    def execute(self, name: str, arguments: dict):
        if name not in self.tools:
            raise ValueError(f"Unknown tool: {name}")

        tool = self.tools[name]

        if not isinstance(arguments, dict):
            raise ValueError("Tool arguments must be a JSON object")

        # Полную схему аргументов MCP проверяет сервер.
        if tool["validate_arguments"]:
            self._validate_arguments(tool["parameters"], arguments)

        logger.info(
            "[TOOL] Выполнение инструмента: %s",
            name
        )
        if name not in ("write_file", "propose_file_edit", "run_command"):
            logger.info("[TOOL] Аргументы: %s", arguments)

        result = tool["function"](**arguments)

        logger.info(
            "[TOOL] Инструмент %s завершил выполнение",
            name
        )

        return result
