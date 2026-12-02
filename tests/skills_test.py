from core.skills import load_skills


skills = load_skills()

for skill in skills:
    print(f"\nName: {skill['name']}")
    print(f"Description: {skill['description']}")
    print(f"Path: {skill['path']}")
    print(f"Content:\n{skill['content']}")



from core.skills import get_skill

print("\nSearching for weather skill:")

skill = get_skill("weather")

if skill:
    print(f"Found: {skill['name']}")
    print(skill["content"])
else:
    print("Skill not found")

print("\nSearching for missing skill:")

skill = get_skill("unknown")

print(skill)
