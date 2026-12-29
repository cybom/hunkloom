"""Collect text from a local Git worktree without importing project code."""

from __future__ import annotations

import fnmatch
import io
import os
import re
import subprocess
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

MAX_FILE = 192 * 1024
MAX_TOTAL = 32 * 1024 * 1024
MAX_FILES = 4096
SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "vendor",
    "__pycache__",
    "coverage",
    ".idea",
    ".next",
    ".nuxt",
    ".ssh",
    ".aws",
    ".config",
    ".terraform",
    "target",
    "build",
    "dist",
    "out",
    ".cache",
    "site-packages",
}
TEXT_EXTENSIONS = {
    "py",
    "pyi",
    "js",
    "mjs",
    "cjs",
    "ts",
    "mts",
    "cts",
    "tsx",
    "jsx",
    "vue",
    "svelte",
    "css",
    "html",
    "scss",
    "rs",
    "rb",
    "go",
    "java",
    "c",
    "h",
    "hpp",
    "cpp",
    "cc",
    "cs",
    "kt",
    "kts",
    "sh",
    "bash",
    "ps1",
    "sql",
    "scala",
    "swift",
    "dart",
    "lua",
    "zig",
    "ex",
    "exs",
    "php",
    "md",
    "mdx",
    "rst",
    "txt",
    "toml",
    "json",
    "yaml",
    "yml",
    "graphql",
    "gql",
    "proto",
    "r",
    "jl",
    "xml",
    "clj",
    "hs",
    "fs",
}
PRIVATE_NAME = re.compile(
    r"(?:^|[._-])(?:env|id_rsa|id_ed25519|authinfo|passwd|passwords?|credentials?|"
    r"secrets?|tokens?|private[-_]?key|kubeconfig|keystore|netrc|npmrc)(?:$|[._-])",
    re.IGNORECASE,
)
MASK = "[REDACTED]"
SECRETS = (
    re.compile(
        r"-----BEGIN [^-\r\n]*PRIVATE KEY-----.*?(?:-----END [^-\r\n]*PRIVATE KEY-----|\Z)",
        re.DOTALL,
    ),
    re.compile(
        r"(?i)\b(?:sk-(?:proj-)?[A-Za-z0-9_-]{16,}|gh[pousr]_[\w]{20,}|github_pat_[\w]{20,}|AKIA[A-Z0-9]{16})\b"
    ),
    re.compile(r"(?i)(?<=bearer )[a-z0-9_.~+/\-=]{8,}"),
    re.compile(r"(?i)(?<=://)[^/\s:@]+:[^/@\s]+(?=@)"),
    re.compile(
        r"""(?ix)(?P<label>\b[\w-]*(?:password|passwd|secret|api[-_]?key|access[-_]?key|token|authorization)\b["']?\s*[:=]\s*)"""
        r"""(?:"[^"\n]*"|'[^'\n]*'|[^\s,;}\]]+)"""
    ),
)


class InputError(ValueError):
    """An actionable problem with the request or repository."""


@dataclass(frozen=True)
class Source:
    path: str
    text: str | None
    before: str | None
    redactions: int = 0

    @property
    def state(self) -> str:
        if self.text is None:
            return "deleted"
        if self.before is None:
            return "added"
        return "modified" if self.before != self.text else "unchanged"

    @property
    def body(self) -> str:
        return self.text if self.text is not None else (self.before or "")


@dataclass
class Workspace:
    files: dict[str, Source]
    base: str
    skipped: Counter[str] = field(default_factory=Counter)


def scrub(text: str) -> tuple[str, int]:
    count = 0
    for rule in SECRETS:

        def replace(m: re.Match) -> str:
            return (m.groupdict().get("label") or "") + MASK + "\n" * m[0].count("\n")

        text, n = rule.subn(replace, text)
        count += n
    return text, count


def make_source(path: str, text: str | None, before: str | None) -> Source:
    now, count = scrub(text or "")
    old, prior = (now, 0) if before == text else scrub(before or "")
    return Source(
        path, None if text is None else now, None if before is None else old, count + prior
    )


def skip_reason(path: str, exclude: tuple[str, ...]) -> str | None:
    p = PurePosixPath(path)
    if (
        p.is_absolute()
        or ".." in p.parts
        or "\\" in path
        or ":" in path
        or any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in path)
    ):
        return "unsafe path"
    if any(fnmatch.fnmatchcase(path, pattern) for pattern in exclude):
        return "excluded"
    if any(bit.lower() in SKIP_DIRS for bit in p.parts[:-1]):
        return "generated / vendor"
    if any(PRIVATE_NAME.search(part) for part in p.parts):
        return "sensitive name"
    name = p.name.lower()
    if name in {
        "package-lock.json",
        "pnpm-lock.yaml",
        "yarn.lock",
        "composer.lock",
    } or name.endswith((".min.js", ".min.css", ".lock", ".map", ".gen.ts", ".generated.py")):
        return "generated / vendor"
    if p.suffix.lower()[1:] not in TEXT_EXTENSIONS and name not in {
        "dockerfile",
        "makefile",
        "justfile",
    }:
        return "unsupported type"
    return None


def _git(root: Path, *args: str, stdin: bytes | None = None) -> bytes:
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        not in {
            "GIT_DIR",
            "GIT_WORK_TREE",
            "GIT_INDEX_FILE",
            "GIT_OBJECT_DIRECTORY",
            "GIT_ALTERNATE_OBJECT_DIRECTORIES",
            "GIT_COMMON_DIR",
        }
    }
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1")
    try:
        run = subprocess.run(
            ["git", "--no-pager", "-c", "core.fsmonitor=false", "-C", str(root), *args],
            capture_output=True,
            input=stdin,
            timeout=30,
            env=env,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise InputError(
            "Git is unavailable or timed out. Check Git and the repository path."
        ) from exc
    if run.returncode:
        raise InputError(f"Git {args[0]} failed. Check the working tree and base revision.")
    return run.stdout


def _batch_blobs(root: Path, entries: list[tuple[str, int]]) -> dict[str, bytes]:
    """Fetch distinct base blobs in one Git process, bounded by the scan limit."""
    lengths = dict(entries)
    if not lengths:
        return {}
    request = "".join(oid + "\n" for oid in lengths).encode("ascii")
    stream = io.BytesIO(_git(root, "cat-file", "--batch", stdin=request))
    output = {}
    for oid, size in lengths.items():
        if stream.readline().strip() != f"{oid} blob {size}".encode("ascii"):
            raise InputError("Base object unavailable. Check that the Git checkout is complete.")
        output[oid] = stream.read(size)
        if stream.read(1) != b"\n":
            raise InputError("Incomplete Git object. Please retry.")
    return output


def _paths(root: Path, *args: str) -> set[str]:
    return {
        item.decode("utf-8", "surrogateescape") for item in _git(root, *args).split(b"\0") if item
    }


def _read_file(root: Path, path: str) -> bytes:
    item = root / path
    if item.resolve(strict=True) != item or not item.is_file():
        raise OSError("symlink or non-regular file")
    with item.open("rb") as f:
        return f.read(MAX_FILE + 1)


def _decode(data: bytes | None) -> str | None:
    if data is None:
        return None
    if b"\0" in data:
        raise ValueError("binary data")
    return data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")


def read_workspace(
    directory: Path,
    base: str = "HEAD",
    untracked: bool = False,
    exclude: tuple[str, ...] = (),
    focus: tuple[str, ...] = (),
) -> Workspace:
    directory = directory.resolve()
    root = Path(_git(directory, "rev-parse", "--show-toplevel").decode().rstrip("\r\n")).resolve()
    if not base or base.startswith("-") or any(c.isspace() for c in base):
        raise InputError("Use a single commit, tag or branch for --base.")
    try:
        rev = (
            _git(root, "rev-parse", "--verify", "--end-of-options", base + "^{commit}")
            .decode()
            .strip()
        )
    except InputError as exc:
        raise InputError("Cannot resolve --base. Commit once or specify a valid revision.") from exc
    original = {}
    for entry in _git(root, "ls-tree", "-rzl", rev).split(b"\0"):
        if not entry:
            continue
        info, name = entry.split(b"\t", 1)
        mode, kind, oid, size = info.split()
        if kind == b"blob" and mode in {b"100644", b"100755"}:
            original[name.decode("utf-8", "surrogateescape")] = (oid.decode(), int(size))
    files = _paths(root, "ls-files", "-z", "--cached")
    if untracked:
        files |= _paths(root, "ls-files", "-z", "--others", "--exclude-standard")
    changed = _paths(
        root,
        "diff",
        "--name-only",
        "-z",
        "--no-renames",
        "--no-ext-diff",
        "--no-textconv",
        rev,
        "--",
    )
    result = Workspace({}, rev[:12])
    total = 0
    order = sorted(files | changed, key=lambda p: (p not in focus, p not in changed, p))
    pending = []
    for path in order:
        reason = skip_reason(path, exclude)
        if reason:
            result.skipped[reason] += 1
            continue
        if total >= MAX_TOTAL or len(pending) >= MAX_FILES:
            result.skipped["scan limit"] += 1
            continue
        blob = original.get(path)
        if blob and blob[1] > MAX_FILE:
            result.skipped["large"] += 1
            continue
        try:
            data = _read_file(root, path) if path in files else None
        except FileNotFoundError:
            data = None
        except (OSError, RuntimeError):
            result.skipped["link / unreadable"] += 1
            continue
        if data is None and not blob:
            continue
        if data and len(data) > MAX_FILE:
            result.skipped["large"] += 1
            continue
        fetch = blob if path in changed or data is None else None
        size = len(data or b"") + (fetch[1] if fetch else 0)
        if total + size > MAX_TOTAL:
            result.skipped["scan limit"] += 1
            continue
        total += size
        pending.append((path, data, fetch))
    blobs = _batch_blobs(root, [item for _, _, item in pending if item])
    for path, data, fetch in pending:
        old = blobs[fetch[0]] if fetch else data if path in original else None
        try:
            result.files[path] = make_source(path, _decode(data), _decode(old))
        except ValueError:
            result.skipped["binary / non-UTF8"] += 1
    return result
