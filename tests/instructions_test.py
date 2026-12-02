
from tools.filesystem import WORKSPACE
from core.instructions import load_instructions


# Создаём тестовую структуру
(WORKSPACE / "AGENTS.md").write_text(
    "Общие инструкции",
    encoding="utf-8",
)

project = WORKSPACE / "projects"
python_project = project / "python"

python_project.mkdir(parents=True, exist_ok=True)

(project / "AGENTS.md").write_text(
    "Инструкции проектов",
    encoding="utf-8",
)

(python_project / "AGENTS.md").write_text(
    "Инструкции Python-проекта",
    encoding="utf-8",
)


# Загружаем инструкции
instructions = load_instructions("projects/python")

for instruction in instructions:
    print(f"\n--- {instruction['path']} ---")
    print(instruction["content"])


# Проверяем загрузку из корня
print("\nRoot instructions:")
print(load_instructions("."))


# Проверяем защиту от выхода за пределы workspace
try:
    load_instructions("../../etc")
except PermissionError as error:
    print(f"\nExpected error: {error}")
