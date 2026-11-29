"""IO helpers with write confinement: everything this skill writes goes under <data dir>/profile/."""
from __future__ import annotations

import json
import os
import re
import unicodedata

PROFILE_DIRNAME = "profile"
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class ProfileError(Exception):
    """A user-facing problem; the CLI prints the message and exits non-zero."""


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except (ValueError, UnicodeDecodeError) as e:
        raise ProfileError("%s is not valid JSON (%s)." % (os.path.basename(path), e))


def dumps(obj):
    return json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def clean_text(value, limit=200):
    """Printable, single-line, length-capped copy of untrusted text (control, zero-width and bidi characters removed)."""
    s = "".join(" " if ch in "\r\n\t" else ch for ch in str(value))
    s = "".join(ch for ch in s if unicodedata.category(ch) not in ("Cc", "Cf"))
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= limit else s[: limit - 3].rstrip() + "..."


def profile_dir(data_dir, create=False):
    """Absolute path of <data dir>/profile, refusing symlinks that would lead outside the data directory."""
    root = os.path.realpath(data_dir)
    path = os.path.join(root, PROFILE_DIRNAME)
    if os.path.islink(path):
        raise ProfileError("%s is a symbolic link; remove it so the skill can write inside the data directory." % path)
    if create:
        os.makedirs(path, mode=0o700, exist_ok=True)
        os.chmod(path, 0o700)
    if os.path.exists(path) and os.path.commonpath([os.path.realpath(path), root]) != root:
        raise ProfileError("%s resolves outside the data directory; refusing to use it." % path)
    return path


def write_profile_file(data_dir, name, text):
    """Write a file under profile/ (directory 0700, file 0600), never through a symlink."""
    if not _NAME.match(name):
        raise ProfileError("Refusing to use file name %r." % name)
    folder = profile_dir(data_dir, create=True)
    gi = os.path.join(folder, ".gitignore")
    if not os.path.lexists(gi):
        _write(gi, "# private work text: keep out of version control\n*\n")
    target = os.path.join(folder, name)
    if os.path.islink(target):
        raise ProfileError("%s is a symbolic link; refusing to write through it." % name)
    _write(target, text)
    return target


def write_demo_input(data_dir, name, text):
    """Only for `demo`: write a synthetic highlights.json or stats.json into a demo directory."""
    if name not in ("highlights.json", "stats.json"):
        raise ProfileError("Refusing to write %r." % name)
    os.makedirs(data_dir, mode=0o700, exist_ok=True)
    target = os.path.join(os.path.realpath(data_dir), name)
    if os.path.islink(target):
        raise ProfileError("%s is a symbolic link; refusing to write through it." % name)
    _write(target, text)


def _write(target, text):
    tmp = target + ".tmp"
    if os.path.lexists(tmp):
        os.unlink(tmp)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(tmp, flags, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, target)


def read_profile_json(data_dir, name, default=None):
    if not _NAME.match(name):
        raise ProfileError("Refusing to use file name %r." % name)
    path = os.path.join(profile_dir(data_dir), name)
    if os.path.islink(path):
        raise ProfileError("%s is a symbolic link; refusing to read it." % name)
    return read_json(path, default)


def read_profile_text(data_dir, name):
    path = os.path.join(profile_dir(data_dir), name)
    if os.path.islink(path):
        raise ProfileError("%s is a symbolic link; refusing to read it." % name)
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return None
