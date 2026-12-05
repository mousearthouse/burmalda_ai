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



from tools.filesystem import read_file

print("\nRead file test:")

# Создаём файл с тестовым содержимым
test_file = WORKSPACE / "test_read.txt"
test_file.write_text("Привет! Это тестовый файл Бурмалды.", encoding="utf-8")

# Проверяем чтение
print(read_file("test_read.txt"))

# Проверяем отсутствующий файл
try:
    read_file("missing.txt")
except FileNotFoundError as error:
    print(f"Expected error: {error}")

# Проверяем попытку прочитать директорию
try:
    read_file("test_folder")
except IsADirectoryError as error:
    print(f"Expected error: {error}")

# Проверяем защиту от выхода за пределы workspace
try:
    read_file("../../etc/passwd")
except PermissionError as error:
    print(f"Expected error: {error}")



from tools.filesystem import write_file

print("\nWrite file test:")

from tools.filesystem import resolve_workspace_path

created_file = resolve_workspace_path("created.txt")

if created_file.exists():
    created_file.unlink()

# Создание нового файла
print(write_file("created.txt", "Файл создан Бурмалдой."))

# Проверяем содержимое
print(read_file("created.txt"))

# Проверяем защиту от перезаписи
try:
    write_file("created.txt", "Новое содержимое")
except FileExistsError as error:
    print(f"Expected error: {error}")

# Проверяем создание вложенных директорий
print(write_file("documents/notes.txt", "Мои заметки"))
print(read_file("documents/notes.txt"))

# Проверяем защиту от выхода за пределы workspace
try:
    write_file("../../outside.txt", "Это не должно записаться")
except PermissionError as error:
    print(f"Expected error: {error}")
