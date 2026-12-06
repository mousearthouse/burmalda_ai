import os
import re
import shutil
import tempfile
from difflib import unified_diff
from hashlib import sha256
from pathlib import Path

from tools import filesystem


def _unified_diff(before: str, after: str, fromfile: str, tofile: str) -> str:
    return "".join(
        line if line.endswith(("\r", "\n")) else line + "\n\\ No newline at end of file\n"
        for line in unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile=fromfile,
            tofile=tofile,
        )
    )


def prepare_file_creation(path: str, content: str) -> tuple[str, str, bytes, str]:
    target = filesystem.resolve_workspace_path(path)
    if target.exists():
        raise FileExistsError(f"Файл уже существует: {path}")
    relative = target.relative_to(filesystem.WORKSPACE.resolve()).as_posix()
    # An empty hash marks a new file without changing the existing SQLite schema.
    return relative, "", content.encode("utf-8"), _unified_diff("", content, "/dev/null", relative)


def prepare_file_edit(path: str, old_text: str, new_text: str) -> tuple[str, str, bytes, str]:
    target = filesystem.resolve_workspace_path(path)
    original = target.read_bytes()
    text = original.decode("utf-8")

    if not old_text and text:
        raise ValueError("Укажи исходный фрагмент для замены")

    old_lines = re.split(r"\r\n|\r|\n", old_text)
    pattern = re.compile(r"(?:\r\n|\r|\n)".join(re.escape(line) for line in old_lines))
    match = pattern.search(text)
    if match is None:
        raise ValueError("Исходный фрагмент не найден")
    if old_text and pattern.search(text, match.start() + 1):
        raise ValueError("Исходный фрагмент встречается несколько раз")

    newline = re.search(r"\r\n|\r|\n", match.group()) or re.search(r"\r\n|\r|\n", text)
    replacement = re.sub(r"\r\n|\r|\n", newline.group() if newline else "\n", new_text)
    updated = text[:match.start()] + replacement + text[match.end():]
    if updated == text:
        raise ValueError("Правка ничего не меняет")

    relative = target.relative_to(filesystem.WORKSPACE.resolve()).as_posix()
    diff = _unified_diff(text, updated, relative, relative)
    return relative, sha256(original).hexdigest(), updated.encode("utf-8"), diff


def apply_file_edit(path: str, original_hash: str, content: bytes) -> bool:
    target = filesystem.resolve_workspace_path(path)
    creating = not original_hash
    if creating:
        if target.exists():
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        target = filesystem.resolve_workspace_path(path)
    else:
        try:
            current = target.read_bytes()
        except (FileNotFoundError, IsADirectoryError):
            return False
        if current == content:
            return True
        if sha256(current).hexdigest() != original_hash:
            return False

    descriptor, name = tempfile.mkstemp(dir=target.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
        if creating:
            # Publish the complete file without replacing a path created in the meantime.
            try:
                os.link(temporary, target)
            except FileExistsError:
                return False
            return True

        shutil.copymode(target, temporary)
        if target.read_bytes() != current:
            return False
        temporary.replace(target)
        return True
    finally:
        if temporary.exists():
            if os.name == "nt":
                temporary.chmod(0o600)
            temporary.unlink()
