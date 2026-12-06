import os
import re
import shutil
import tempfile
from difflib import unified_diff
from hashlib import sha256
from pathlib import Path

from tools import filesystem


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
    diff = "".join(
        line if line.endswith(("\r", "\n")) else line + "\n\\ No newline at end of file\n"
        for line in unified_diff(
            text.splitlines(keepends=True),
            updated.splitlines(keepends=True),
            fromfile=relative,
            tofile=relative,
        )
    )
    return relative, sha256(original).hexdigest(), updated.encode("utf-8"), diff


def apply_file_edit(path: str, original_hash: str, content: bytes) -> bool:
    target = filesystem.resolve_workspace_path(path)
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
