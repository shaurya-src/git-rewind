"""Path confinement: every write, directory creation and deletion goes through here.

A write is allowed only when the path, after resolving `..` and symlinks, is inside a registered root (the data
directory, which also holds the report directory). The final path component may not be a symlink. Files are created
0600 and directories 0700. `clean` deletes a data directory only when it carries the marker this tool created.
"""
from __future__ import annotations

import os
import shutil

MARKER = ".git-rewind-data"
_MARKER_TEXT = "Created by git-rewind. `rewind.py clean --yes` deletes this whole folder.\n"
_GITIGNORE = "# git-rewind data may contain private repo names and commit messages\n*\n"
_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_roots = []


class PathError(RuntimeError):
    pass


def _real(path):
    return os.path.realpath(os.path.abspath(path))


def _inside(real, root):
    return real == root or real.startswith(root.rstrip(os.sep) + os.sep)


def register_root(path):
    r = _real(path)
    if r not in _roots:
        _roots.append(r)
    return r


def confine(path):
    """Return the absolute path if it may be written, else raise PathError. Never echoes anything but the reason."""
    if not _roots:
        raise PathError("Refusing to write: no data directory has been set up for this run.")
    ab = os.path.abspath(path)
    real = _real(ab)
    if not any(_inside(real, r) for r in _roots):
        raise PathError("Refusing to write outside the data directory (a '..' or a symlink leads out of it).")
    if os.path.islink(ab):
        raise PathError("Refusing to write through a symlink.")
    return ab


def makedirs(path):
    ab = confine(path)
    todo = []
    while not os.path.isdir(ab):
        todo.append(ab)
        parent = os.path.dirname(ab)
        if parent == ab:
            break
        ab = parent
    for d in reversed(todo):
        confine(d)
        os.mkdir(d, 0o700)


def open_write(path, mode="w", encoding="utf-8"):
    """Open `path` for writing (mode 'w' or 'wb') as a new 0600 file inside a registered root."""
    ab = confine(path)
    makedirs(os.path.dirname(ab))
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | _NOFOLLOW
    fd = os.open(ab, flags, 0o600)
    return os.fdopen(fd, mode, encoding=None if "b" in mode else encoding)


def write_text(path, text):
    """Atomic write: a sibling temp file, then rename."""
    ab = confine(path)
    tmp = ab + ".tmp"
    with open_write(tmp) as f:
        f.write(text)
    os.replace(confine(tmp), ab)


def restrict(path):
    """Make a file we did not create ourselves (the browser's PDF) owner-only."""
    os.chmod(confine(path), 0o600)


def remove(path):
    os.remove(confine(path))


def _has_legacy_gitignore(directory):
    try:
        with open(os.path.join(directory, ".gitignore"), encoding="utf-8", errors="replace") as f:
            return "git-rewind data" in f.read()
    except OSError:
        return False


def ensure_data_dir(path):
    """Create or adopt the data directory, register it as a write root, and make git ignore everything in it.

    A non-empty directory that this tool did not create is refused: `clean` trusts the marker file, so the marker
    must never be placed in somebody's project folder.
    """
    ab = os.path.abspath(path)
    if os.path.islink(ab):
        raise PathError("The data directory may not be a symlink.")
    fresh = not os.path.exists(ab)
    if fresh:
        os.makedirs(ab, mode=0o700)
    elif not os.path.isdir(ab):
        raise PathError("The data directory path exists and is not a directory.")
    marker = os.path.join(ab, MARKER)
    if not fresh and not os.path.exists(marker):
        names = [n for n in os.listdir(ab)]
        legacy = os.path.exists(os.path.join(ab, "raw", "manifest.json")) or _has_legacy_gitignore(ab)
        if names and not legacy:
            raise PathError("That directory is not empty and was not created by git-rewind. Use a new or empty folder "
                            "with --dir (the default is ./git-rewind-data).")
    os.chmod(ab, 0o700)
    register_root(ab)
    if not os.path.exists(marker):
        write_text(marker, _MARKER_TEXT)
    gi = os.path.join(ab, ".gitignore")
    if not os.path.exists(gi):
        write_text(gi, _GITIGNORE)
    return ab


def clean(path, yes):
    """Delete the data directory. Returns (ok, message). Needs the marker file and yes=True."""
    ab = os.path.abspath(path)
    if not os.path.lexists(ab):
        return True, "Nothing to clean: that directory does not exist."
    if os.path.islink(ab) or not os.path.isdir(ab):
        return False, "Refusing: the path is not a plain directory."
    if not os.path.isfile(os.path.join(ab, MARKER)):
        return False, (f"Refusing: the directory has no {MARKER} marker, so git-rewind did not create it. If it is yours "
                       f"and you are sure, create an empty file named {MARKER} inside it and run clean again.")
    real = _real(ab)
    home, cwd = _real(os.path.expanduser("~")), _real(os.getcwd())
    if real == os.path.dirname(real) or real == home or _inside(cwd, real):
        return False, "Refusing: that directory is the filesystem root, your home folder, or contains the current directory."
    files = size = 0
    for base, _dirs, names in os.walk(real):
        for n in names:
            files += 1
            try:
                size += os.lstat(os.path.join(base, n)).st_size
            except OSError:
                pass
    if not yes:
        return False, f"Would delete {files} files ({size:,} bytes) in the data directory. Run again with --yes to delete it."
    shutil.rmtree(real)
    return True, f"Deleted the data directory ({files} files, {size:,} bytes)."
