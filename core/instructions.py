from pathlib import Path

from tools.filesystem import WORKSPACE


def load_instructions(path: str = ".") -> list[dict]:
    """
    Загружает AGENTS.md из указанной директории
    и всех её родительских директорий внутри workspace.
    """

    workspace = WORKSPACE.resolve()
    current = (workspace / path).resolve()

    try:
        current.relative_to(workspace)
    except ValueError:
        raise PermissionError(
            "Cannot load instructions outside workspace"
        )

    if not current.is_dir():
        raise NotADirectoryError(f"Not a directory: {path}")

    directories = [current, *current.parents]
    directories = [
        directory
        for directory in directories
        if directory == workspace or workspace in directory.parents
    ]

    # Читаем инструкции от корня workspace к текущей директории.
    directories.reverse()

    instructions = []

    for directory in directories:
        instruction_file = directory / "AGENTS.md"

        if instruction_file.is_file():
            instructions.append({
                "path": str(instruction_file.relative_to(workspace)),
                "content": instruction_file.read_text(encoding="utf-8"),
            })

    return instructions
