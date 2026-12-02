from tools.filesystem import list_directory, WORKSPACE

# Создаём тестовые файлы и каталоги
(WORKSPACE / "test_folder").mkdir(exist_ok=True)
(WORKSPACE / "test_file.txt").touch(exist_ok=True)

# Проверяем содержимое workspace
print("Workspace:")
print(list_directory())

# Проверяем вложенную директорию
print("\nTest folder:")
print(list_directory("test_folder"))

# Проверяем защиту от выхода за пределы workspace
print("\nSecurity test:")

try:
    list_directory("../../etc")
except PermissionError as error:
    print(f"Expected error: {error}")
