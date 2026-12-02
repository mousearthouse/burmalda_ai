from tools.skills import list_skills, load_skill

print("Available skills:")
print(list_skills())

print("\nLoading weather skill:")
print(load_skill("weather"))

print("\nLoading unknown skill:")

try:
    load_skill("unknown")
except ValueError as error:
    print(f"Expected error: {error}")
