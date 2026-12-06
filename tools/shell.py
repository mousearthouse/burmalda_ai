import logging
import os
import platform
import re
import subprocess
import time
import uuid

from pathlib import Path
from typing import Any

from tools.filesystem import WORKSPACE


logger = logging.getLogger("burmalda.shell")

SHELL_ROOT = WORKSPACE.resolve()
SANDBOX_IMAGE = "burmalda-sandbox:latest"

DEFAULT_TIMEOUT = 30
MAX_TIMEOUT = 120
MAX_OUTPUT_LENGTH = 12000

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

OUTSIDE_PATH_PATTERNS = [
    r"[A-Za-z]:[\\/]",
    r"\\\\",
    r"\.\.[\\/]",
    r"~/",
    r"\$HOME",
    r"\$env:USERPROFILE",
    r"\$env:HOMEDRIVE",
    r"\$env:HOMEPATH",
]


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

    return (
        command,
        str(working_directory),
        _normalize_timeout(timeout_seconds),
    )


def _container_working_directory(host_directory: Path) -> str:
    """Преобразует путь хоста в путь внутри контейнера."""

    relative = host_directory.relative_to(SHELL_ROOT)

    if str(relative) == ".":
        return "/workspace"

    return f"/workspace/{relative.as_posix()}"


def _cleanup_container(container_name: str) -> None:
    """Пытается удалить контейнер после прерывания выполнения."""

    try:
        subprocess.run(
            ["docker", "rm", "-f", container_name],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except Exception:
        logger.exception("[SHELL] Не удалось удалить контейнер")


def run_command(
    command: str,
    cwd: str | None = None,
    timeout_seconds: int = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    """Выполняет Bash-команду в изолированном Docker-контейнере."""

    started_at = time.monotonic()

    logger.info("=" * 60)
    logger.info("[SHELL] Получен запрос")
    logger.info("[SHELL] Команда: %s", command)
    logger.info("[SHELL] Рабочая директория: %s", cwd or ".")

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
        if platform.system() != "Linux":
            raise RuntimeError(
                "Docker sandbox сейчас поддерживается только на Linux."
            )

        working_directory = _resolve_working_directory(cwd)
        container_cwd = _container_working_directory(working_directory)
        timeout_seconds = _normalize_timeout(timeout_seconds)

        container_name = f"burmalda-sandbox-{uuid.uuid4().hex[:12]}"

        docker_args = [
            "docker", "run",
            "--rm",
            "--init",
            "--name", container_name,
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--pids-limit=64",
            "--memory=256m",
            "--memory-swap=256m",
            "--cpus=1",
            "--tmpfs", "/tmp:rw,nosuid,nodev,size=64m",
            "--mount",
            f"type=bind,src={SHELL_ROOT},dst=/workspace",
            "--workdir", container_cwd,
            "--user", f"{os.getuid()}:{os.getgid()}",
            "--env", "HOME=/tmp",
            "--env", "PYTHONUTF8=1",
            "--entrypoint", "/bin/bash",
            SANDBOX_IMAGE,
            "--noprofile",
            "--norc",
            "-c",
            command,
        ]

        logger.info("[SHELL] Запуск Docker-контейнера")
        logger.info("[SHELL] Образ: %s", SANDBOX_IMAGE)
        logger.info("[SHELL] Контейнерный cwd: %s", container_cwd)

        process_started = time.monotonic()

        try:
            result = subprocess.run(
                docker_args,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_seconds,
            )
        except subprocess.TimeoutExpired:
            logger.error("[SHELL] Превышен тайм-аут")
            _cleanup_container(container_name)

            return {
                "success": False,
                "blocked": False,
                "command": command,
                "error": f"Превышен тайм-аут {timeout_seconds} секунд.",
            }

        duration = time.monotonic() - process_started

        stdout = result.stdout or ""
        stderr = result.stderr or ""

        output = stdout

        if stderr:
            output += ("\n" if output else "") + stderr

        truncated = len(output) > MAX_OUTPUT_LENGTH

        if truncated:
            output = output[:MAX_OUTPUT_LENGTH] + "\n\n[Вывод обрезан.]"

        response = {
            "success": result.returncode == 0,
            "blocked": False,
            "command": command,
            "shell": "Bash (Docker)",
            "cwd": str(working_directory),
            "exit_code": result.returncode,
            "output": output,
            "truncated": truncated,
        }

        logger.info("[SHELL] Код завершения: %s", result.returncode)
        logger.info("[SHELL] Время выполнения: %.2f сек.", duration)
        logger.info("[SHELL] stdout: %s символов", len(stdout))
        logger.info("[SHELL] stderr: %s символов", len(stderr))
        logger.info(
            "[SHELL] Общее время: %.2f сек.",
            time.monotonic() - started_at,
        )
        logger.info("=" * 60)

        return response

    except Exception as error:
        logger.exception("[SHELL] Ошибка выполнения")

        return {
            "success": False,
            "blocked": isinstance(error, PermissionError),
            "command": command,
            "error": str(error),
        }
