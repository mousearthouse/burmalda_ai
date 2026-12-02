from pathlib import Path


# Корень рабочей директории агента.
WORKSPACE = Path(__file__).resolve().parent.parent / "workspace"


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
