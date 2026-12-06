from pathlib import Path


# Корень рабочей директории агента.
WORKSPACE = Path(__file__).resolve().parent.parent / "workspace"
WORKSPACE.mkdir(parents=True, exist_ok=True)

WORKSPACE.mkdir(parents=True, exist_ok=True)


def resolve_workspace_path(path: str = ".") -> Path:
    """
    Преобразует относительный путь в абсолютный
    и проверяет, что он находится внутри workspace.
    """

    workspace = WORKSPACE.resolve()
    target = (workspace / path).resolve()

    try:
        target.relative_to(workspace)
    except ValueError:
        raise PermissionError(
            "Access outside workspace is forbidden"
        )

    return target


def list_directory(path: str = ".") -> list[dict]:
    """
    Возвращает список файлов и директорий
    внутри указанного каталога workspace.
    """

    target = resolve_workspace_path(path)

    if not target.exists():
        raise FileNotFoundError(f"Directory does not exist: {path}")

    if not target.is_dir():
        raise NotADirectoryError(f"Not a directory: {path}")

    entries = []

    for item in sorted(target.iterdir(), key=lambda entry: entry.name.lower()):
        entries.append({
            "name": item.name,
            "type": "directory" if item.is_dir() else "file",
        })

    return entries


def read_file(path: str) -> str:
    """
    Читает текстовый файл внутри workspace.
    """

    target = resolve_workspace_path(path)

    if not target.exists():
        raise FileNotFoundError(f"File does not exist: {path}")

    if not target.is_file():
        raise IsADirectoryError(f"Not a file: {path}")

    return target.read_text(encoding="utf-8")



def write_file(path: str, content: str) -> dict:
    """
    Создаёт новый текстовый файл внутри workspace.
    Не допускает перезапись существующих файлов.
    """

    target = resolve_workspace_path(path)

    if target.exists():
        if target.is_dir():
            raise IsADirectoryError(f"Not a file: {path}")

        raise FileExistsError(f"File already exists: {path}")

    target.parent.mkdir(parents=True, exist_ok=True)

    # Проверяем путь повторно после создания директорий.
    target = resolve_workspace_path(path)

    if target.exists():
        raise FileExistsError(f"File already exists: {path}")

    with target.open("x", encoding="utf-8") as file:
        file.write(content)

    return {
        "path": str(target.relative_to(WORKSPACE.resolve())),
        "bytes_written": target.stat().st_size,
    }

