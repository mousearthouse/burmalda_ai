from core.skills import load_skills, get_skill


def list_skills() -> list[dict]:
    """
    Возвращает список доступных навыков
    без загрузки их полных инструкций в контекст модели.
    """

    return [
        {
            "name": skill["name"],
            "description": skill["description"],
        }
        for skill in load_skills()
    ]


def load_skill(name: str) -> dict:
    """
    Загружает полное содержимое навыка по имени.
    """

    skill = get_skill(name)

    if skill is None:
        raise ValueError(f"Unknown skill: {name}")

    return {
        "name": skill["name"],
        "description": skill["description"],
        "content": skill["content"],
    }
