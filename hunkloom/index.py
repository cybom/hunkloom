"""Static, deliberately conservative import edges and transparent ranking."""

from __future__ import annotations

import ast
import math
import posixpath
import re
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from pathlib import PurePosixPath

from .source import InputError, Workspace

JS_EXT = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts", ".vue", ".svelte")
JS_IMPORT = re.compile(
    r"""(?:\bfrom\s*|\bimport\s*(?:\(\s*)?|\brequire\s*\(\s*)["'](\.{1,2}/[^"'\n]+)["']"""
)
DECL = re.compile(
    r"^\s*(?:(?:export|default|declare|pub|public|private|consteval|static|async|abstract)\s+)*"
    r"(?:class|function|def|fn|func|interface|type|enum|struct|trait|impl|const|let|var|"
    r"module|namespace|record|object|package)\s+[\w$]+|^#{1,5}\s"
)
TEST = re.compile(r"(^|[/_.-])(__tests__|tests?|specs?)([/_.-]|$)", re.IGNORECASE)


@dataclass(frozen=True)
class Rank:
    path: str
    score: int
    reasons: list[str]
    trail: list[str]
    matches: list[str]
    outline: list[int]
    is_test: bool


def terms(text: str) -> list[str]:
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    result = []
    for word in re.findall(r"[a-zA-Z0-9]{2,}|[\u3400-\u9fff]+", text.lower()):
        if ord(word[0]) > 255 and len(word) > 1:
            result.extend(word[i : i + 2] for i in range(len(word) - 1))
        else:
            result.append(word)
    return result


def _python(text: str) -> tuple[list[tuple[int, str]], list[int]]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, OverflowError):
        return [], []
    imports, signatures = [], []
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            imports.extend((0, alias.name) for alias in n.names)
        elif isinstance(n, ast.ImportFrom):
            module = n.module or ""
            if module:
                imports.append((n.level, module))
            imports.extend((n.level, (module + "." + a.name).strip(".")) for a in n.names)
        elif isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            signatures.append(n.lineno)
    return imports, sorted(signatures)


def _python_target(path: str, level: int, name: str, names: set[str]) -> str | None:
    base = posixpath.dirname(path)
    if level:
        roots = [posixpath.normpath(posixpath.join(base, *[".."] * (level - 1)))]
    else:
        roots = ["", "src", base]
    for parent in roots:
        origin = posixpath.normpath(posixpath.join(parent, name.replace(".", "/")))
        for suffix in (".py", "/__init__.py", ".pyi"):
            if origin + suffix in names:
                return origin + suffix
    return None


def _js_target(path: str, name: str, names: set[str]) -> str | None:
    target = posixpath.normpath(posixpath.join(posixpath.dirname(path), name))
    if target in names:
        return target
    # NodeNext projects often spell a source import with its compiled extension.
    stem, ext = posixpath.splitext(target)
    if ext in (".js", ".mjs", ".cjs", ".jsx"):
        target = stem
    for candidate in (target, target + "/index"):
        for extension in JS_EXT:
            if candidate + extension in names:
                return candidate + extension
    return None


def analyze(ws: Workspace) -> tuple[dict[str, set[str]], dict[str, list[int]]]:
    names = set(ws.files)
    graph: dict[str, set[str]] = {p: set() for p in names}
    outlines = {}
    for path, source in ws.files.items():
        sig = []
        ext = PurePosixPath(path).suffix
        if ext in {".py", ".pyi"}:
            imports, sig = _python(source.body)
            for level, name in imports:
                target = _python_target(path, level, name, names)
                if target and path != target:
                    graph[path].add(target)
        elif ext in JS_EXT:
            for spec in JS_IMPORT.findall(source.body):
                target = _js_target(path, spec, names)
                if target and path != target:
                    graph[path].add(target)
        outlines[path] = sig or [
            i for i, line in enumerate(source.body.splitlines(), 1) if DECL.match(line)
        ]
    return graph, outlines


def rank(
    ws: Workspace,
    focus: tuple[str, ...],
    query: str,
) -> tuple[list[Rank], dict[str, set[str]]]:
    if set(focus) - set(ws.files):
        raise InputError("A focus or pin is missing, excluded or not a tracked text file.")
    if not ws.files:
        raise InputError("No eligible text files. Check exclusions or try --untracked.")
    graph, outlines = analyze(ws)
    reverse = defaultdict(set)
    for src, deps in graph.items():
        for dep in deps:
            reverse[dep].add(src)

    words = set(terms(query)) - {
        "the",
        "and",
        "this",
        "for",
        "that",
        "are",
        "or",
        "is",
        "to",
        "of",
        "be",
        "how",
        "what",
        "do",
        "my",
        "can",
        "in",
        "on",
        "an",
        "it",
        "with",
        "as",
    }
    counts: dict[str, Counter[str]] = {}
    occurrence: Counter[str] = Counter()
    for path, file in ws.files.items():
        counts[path] = Counter(w for w in terms(file.body) if w in words) if words else Counter()
        for w in set(terms(path)) & words:
            counts[path][w] += 8
        occurrence.update(counts[path].keys())
    scores = {
        p: round(
            sum(
                (1 + math.log(n)) * math.log(1 + len(ws.files) / occurrence[w]) * 5
                for w, n in sorted(items.items())
            )
        )
        for p, items in counts.items()
    }
    seeds = list(dict.fromkeys(focus))
    seeds += sorted(p for p, f in ws.files.items() if f.state != "unchanged" and p not in seeds)
    if not seeds:
        seeds = sorted((p for p in counts if scores[p]), key=lambda p: (-scores[p], p))[:3]
    if not seeds:
        raise InputError(
            "No changes or query hits. Pass --focus path, --query words or --base REV."
        )

    trails = {p: [p] for p in seeds}
    queue = deque(seeds)
    while queue:
        here = queue.popleft()
        if len(trails[here]) >= 4:
            continue
        for other in sorted(reverse[here] | graph[here]):
            if other not in trails:
                trails[other] = [*trails[here], other]
                queue.append(other)

    result = []
    for p, f in ws.files.items():
        reasons = []
        value = 0
        if p in focus:
            reasons.append("focus")
            value += 220
        if f.state != "unchanged":
            reasons.append(f.state)
            value += 180
        trail = trails.get(p, [])
        distance = len(trail) - 1
        if distance > 0:
            kind = "caller" if p in reverse[trail[-2]] else "dependency"
            reasons.append(kind if distance == 1 else f"{distance} hops")
            value += (0, 86 if kind == "caller" else 74, 36, 14)[distance]
        if counts[p]:
            reasons.append("query")
            value += min(96, max(8, scores[p]))
        if not value:
            continue
        is_test = bool(TEST.search(p))
        if is_test:
            value += 32
            reasons.append("test")
        result.append(Rank(p, value, reasons, trail, sorted(counts[p]), outlines[p], is_test))
    return sorted(result, key=lambda r: (-r.score, r.path)), graph
