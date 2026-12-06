
from pathlib import Path

from tools.filesystem import WORKSPACE

BUILTIN_SKILLS = (
    Path(__file__).resolve().parent.parent / "skills"
)


def _load_skills_from(directory: Path, base_path: Path) -> list[dict]:
    """Загружает навыки из указанной директории."""

    if not directory.exists():
        return []

    skills = []

    for skill_file in directory.rglob("SKILL.md"):
        skill_path = skill_file.resolve()

        # Не разрешаем выходить за пределы директории навыков.
        try:
            skill_path.relative_to(base_path.resolve())
        except ValueError:
            continue

        content = skill_path.read_text(encoding="utf-8")

        name = skill_file.parent.name
        description = ""

        lines = content.splitlines()

        if lines and lines[0].strip() == "---":
            for line in lines[1:]:
                if line.strip() == "---":
                    break

                if line.startswith("name:"):
                    name = line.split(":", 1)[1].strip()

                elif line.startswith("description:"):
                    description = line.split(":", 1)[1].strip()

        skills.append({
            "name": name,
            "description": description,
            "path": str(skill_path),
            "content": content,
        })

    return skills


def load_builtin_skills() -> list[dict]:
    """Загружает встроенные навыки приложения."""
    return _load_skills_from(
        BUILTIN_SKILLS,
        BUILTIN_SKILLS,
    )


def load_user_skills() -> list[dict]:
    """Загружает пользовательские навыки из workspace."""
    return _load_skills_from(
        WORKSPACE / "skills",
        WORKSPACE.resolve(),
    )


def load_skills() -> list[dict]:
    """
    Загружает все навыки.
    Пользовательские навыки имеют приоритет при совпадении имён.
    """
    skills_by_name = {}

    for skill in load_builtin_skills():
        skills_by_name[skill["name"]] = skill

    for skill in load_user_skills():
        skills_by_name[skill["name"]] = skill

    return list(skills_by_name.values())


def get_skill(name: str) -> dict | None:
    """Возвращает навык по имени."""

    for skill in load_skills():
        if skill["name"] == name:
            return skill

    return None
