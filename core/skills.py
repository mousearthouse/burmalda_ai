from pathlib import Path

from tools.filesystem import WORKSPACE


def load_skills() -> list[dict]:
    """
    Находит все SKILL.md внутри workspace/skills
    и загружает их содержимое и метаданные.
    """

    skills_dir = WORKSPACE / "skills"

    if not skills_dir.exists():
        return []

    skills = []

    for skill_file in skills_dir.rglob("SKILL.md"):
        # Проверяем, что файл находится внутри workspace.
        skill_path = skill_file.resolve()

        try:
            skill_path.relative_to(WORKSPACE.resolve())
        except ValueError:
            continue

        content = skill_path.read_text(encoding="utf-8")

        name = skill_file.parent.name
        description = ""

        # Извлекаем простые YAML-поля name и description.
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
            "path": str(skill_path.relative_to(WORKSPACE.resolve())),
            "content": content,
        })

    return skills


def get_skill(name: str) -> dict | None:
    """
    Возвращает навык по имени.
    Если навык не найден, возвращает None.
    """

    for skill in load_skills():
        if skill["name"] == name:
            return skill

    return None
