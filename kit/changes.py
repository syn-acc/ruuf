"""Pure, bounded application of literal source edits."""

import re


LIMIT = 64 * 1024
_REVISION = re.compile(r"[^\x00\s]+")


def _text(value, label):
    if not isinstance(value, str) or "\x00" in value:
        raise ValueError(f"{label} must be NUL-free text")
    try:
        size = len(value.encode("utf-8"))
    except UnicodeEncodeError as exc:
        raise ValueError(f"{label} must be UTF-8 text") from exc
    if size > LIMIT:
        raise ValueError(f"{label} exceeds 64 KiB")
    return value


def _path(path):
    if (not isinstance(path, str) or not path or "\x00" in path
            or path.startswith(("/", "\\")) or "\\" in path
            or any(part in ("", ".", "..") for part in path.split("/"))):
        raise ValueError("invalid edit path")
    return path


def apply_edits(base, current, files, edits):
    """Apply a bounded, ordered set of unique literal edits atomically.

    ``files`` is the caller-provided permitted path-to-text mapping.  Edits
    cannot create paths outside that mapping.
    """
    if (not isinstance(base, str) or not isinstance(current, str)
            or not base or not current or not _REVISION.fullmatch(base)
            or not _REVISION.fullmatch(current) or base != current):
        raise ValueError("base and current revisions must be matching, nonempty values")
    if not isinstance(files, dict) or not isinstance(edits, (list, tuple)) or not 1 <= len(edits) <= 16:
        raise ValueError("invalid files or edit count")
    original = {}
    for path, text in files.items():
        original[_path(path)] = _text(text, "file")
    result = dict(original)
    for edit in edits:
        if not isinstance(edit, dict) or set(edit) != {"path", "old", "new"}:
            raise ValueError("each edit must contain exactly path, old and new")
        path = _path(edit["path"])
        old, new = _text(edit["old"], "old"), _text(edit["new"], "new")
        if path not in result:
            raise ValueError("edit path is outside the trusted files mapping")
        if not old:
            raise ValueError("old text must be nonempty")
        text = result[path]
        positions = []
        start = 0
        while (found := text.find(old, start)) >= 0:
            positions.append(found)
            start = found + 1
        if len(positions) != 1:
            raise ValueError("old text must occur exactly once")
        updated = text.replace(old, new, 1)
        if updated == text:
            raise ValueError("edit has no effect")
        _text(updated, "result")
        result[path] = updated
    changed = {path: text for path, text in result.items() if original.get(path) != text}
    if not changed:
        raise ValueError("edit sequence has no net effect")
    return changed
