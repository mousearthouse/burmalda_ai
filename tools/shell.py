
import os
import platform
import re
import shutil
import subprocess
import time
import logging

from pathlib import Path
from typing import Any

from tools.filesystem import WORKSPACE

logger = logging.getLogger("burmalda.shell")

# Единственная разрешённая рабочая директория
SHELL_ROOT = WORKSPACE.resolve()

DEFAULT_TIMEOUT = 30
MAX_TIMEOUT = 120
MAX_OUTPUT_LENGTH = 12000


# Блокировка известных опасных операций
DANGEROUS_PATTERNS = [
    r"\brm\s+-[a-z]*r[a-z]*f",
    r"\brmdir\b",
    r"\bRemove-Item\b",
    r"\bdel(?:ete)?\s+/[fsq]",
    r"\bformat(?:\.com)?\b",
    r"\bdiskpart\b",
    r"\bshutdown\b",
    r"\bStop-Computer\b",
    r"\bRestart-Computer\b",
    r"\breg\s+delete\b",
    r"\bClear-Disk\b",
    r"\bInitialize-Disk\b",
]

# Подозрительные конструкции для дополнительной проверки.
# Это не полноценный анализатор PowerShell/Bash.
OUTSIDE_PATH_PATTERNS = [
    r"[A-Za-z]:[\\/]",          # C:\ или D:/
    r"\\\\",                    # UNC-пути
    r"\.\.[\\/]",               # Переход на уровень выше
    r"~/",                      # Домашняя директория Unix
    r"\$HOME",
    r"\$env:USERPROFILE",
    r"\$env:HOMEDRIVE",
    r"\$env:HOMEPATH",
]


def _detect_shell() -> tuple[list[str], str]:
    """Определяет доступную системную оболочку."""

    if platform.system() == "Windows":
        powershell = shutil.which("pwsh")

        if powershell:
            return [
                powershell,
                "-NoLogo",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
            ], "PowerShell 7"

        powershell = shutil.which("powershell.exe")

        if powershell:
            return [
                powershell,
                "-NoLogo",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
            ], "Windows PowerShell 5.1"

        raise RuntimeError("PowerShell не найден.")

    bash = shutil.which("bash")

    if bash:
        return [bash, "--noprofile", "--norc", "-c"], "Bash"

    raise RuntimeError("Bash не найден.")


def _check_command(command: str) -> str | None:
    """Базовая проверка команды."""

    normalized = command.strip()

    if not normalized:
        return "Команда не может быть пустой."

    for pattern in DANGEROUS_PATTERNS:
        if re.search(pattern, normalized, re.IGNORECASE):
            return "Команда заблокирована проверкой безопасности."

    for pattern in OUTSIDE_PATH_PATTERNS:
        if re.search(pattern, normalized, re.IGNORECASE):
            return (
                "Команда содержит абсолютный путь или конструкцию, "
                "которая может обращаться за пределы workspace."
            )

    return None


def _resolve_working_directory(cwd: str | None) -> Path:
    """Разрешает рабочую директорию только внутри workspace."""

    if cwd:
        requested = Path(cwd).expanduser()

        if not requested.is_absolute():
            requested = SHELL_ROOT / requested
    else:
        requested = SHELL_ROOT

    resolved = requested.resolve()

    try:
        resolved.relative_to(SHELL_ROOT)
    except ValueError:
        raise PermissionError(
            "Shell access outside workspace is forbidden."
        )

    if not resolved.exists():
        raise FileNotFoundError(
            f"Directory does not exist: {resolved}"
        )

    if not resolved.is_dir():
        raise NotADirectoryError(
            f"Not a directory: {resolved}"
        )

    return resolved


def _normalize_timeout(timeout_seconds: int) -> int:
    return max(1, min(int(timeout_seconds), MAX_TIMEOUT))


def prepare_command(
    command: str,
    cwd: str | None = None,
    timeout_seconds: int = DEFAULT_TIMEOUT,
) -> tuple[str, str, int]:
    error = _check_command(command)
    if error:
        raise ValueError(error)
    working_directory = _resolve_working_directory(cwd)
    return command, str(working_directory), _normalize_timeout(timeout_seconds)


def run_command(
    command: str,
    cwd: str | None = None,
    timeout_seconds: int = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    """Выполняет команду внутри workspace."""

    started_at = time.monotonic()

    logger.info("=" * 60)
    logger.info("[SHELL] Получен запрос")
    logger.info("[SHELL] Команда: %s", command)
    logger.info("[SHELL] Рабочая директория: %s", cwd or ".")
    logger.info("[SHELL] Разрешённый корень: %s", SHELL_ROOT)

    security_error = _check_command(command)

    if security_error:
        logger.warning("[SHELL] Команда заблокирована: %s", security_error)

        return {
            "success": False,
            "blocked": True,
            "error": security_error,
            "command": command,
        }

    try:
        working_directory = _resolve_working_directory(cwd)

        timeout_seconds = _normalize_timeout(timeout_seconds)

        shell_args, shell_name = _detect_shell()

        logger.info("[SHELL] Оболочка: %s", shell_name)
        logger.info("[SHELL] cwd: %s", working_directory)

        env = os.environ.copy()

        if platform.system() == "Windows":
            env["PYTHONUTF8"] = "1"

            # Для корректного UTF-8 вывода PowerShell
            if shell_name == "Windows PowerShell 5.1":
                command = (
                    "[Console]::OutputEncoding = "
                    "New-Object System.Text.UTF8Encoding($false); "
                    "$OutputEncoding = "
                    "[Console]::OutputEncoding; "
                    + command
                )

        logger.info("[SHELL] Запуск команды")

        process_started = time.monotonic()

        result = subprocess.run(
            shell_args + [command],
            cwd=str(working_directory),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            env=env,
        )

        duration = time.monotonic() - process_started

        stdout = result.stdout or ""
        stderr = result.stderr or ""

        output = stdout

        if stderr:
            output += ("\n" if output else "") + stderr

        truncated = len(output) > MAX_OUTPUT_LENGTH

        if truncated:
            output = (
                output[:MAX_OUTPUT_LENGTH]
                + "\n\n[Вывод обрезан.]"
            )

        response = {
            "success": result.returncode == 0,
            "blocked": False,
            "command": command,
            "shell": shell_name,
            "cwd": str(working_directory),
            "exit_code": result.returncode,
            "output": output,
            "truncated": truncated,
        }

        logger.info("[SHELL] Код завершения: %s", result.returncode)
        logger.info("[SHELL] Время выполнения: %.2f сек.", duration)
        logger.info("[SHELL] stdout: %s символов", len(stdout))
        logger.info("[SHELL] stderr: %s символов", len(stderr))
        logger.info("[SHELL] Общее время: %.2f сек.",
                    time.monotonic() - started_at)

        logger.info("=" * 60)

        return response

    except subprocess.TimeoutExpired:
        logger.error("[SHELL] Превышен тайм-аут")

        return {
            "success": False,
            "blocked": False,
            "command": command,
            "error": f"Превышен тайм-аут {timeout_seconds} секунд.",
        }

    except Exception as error:
        logger.exception("[SHELL] Ошибка выполнения")

        return {
            "success": False,
            "blocked": isinstance(error, PermissionError),
            "command": command,
            "error": str(error),
        }
