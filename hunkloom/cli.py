"""Command-line entry points. Outputs use LF on every platform."""

from __future__ import annotations

import argparse
import json
import sys
from importlib import resources
from pathlib import Path

from . import __version__
from .demo import QUERY, demo
from .pack import Pack, build
from .source import InputError, read_workspace


def report(pack: Pack, example: bool = False) -> str:
    ui = resources.files("hunkloom").joinpath("ui")

    def read(name: str) -> str:
        return ui.joinpath(name).read_text(encoding="utf-8")

    document = (
        read("shell.html")
        .replace("/*STYLE*/", read("style.css"))
        .replace("/*APP*/", read("app.js"))
    )
    data = pack.manifest(interactive=True)
    data["example"] = example
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return document.replace("/*DATA*/", payload)


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="hunkloom", description="Build a review prompt from Git changes and nearby code."
    )
    p.add_argument("--version", action="version", version=__version__)
    commands = p.add_subparsers(dest="command", required=True)
    for name, help_text in [
        ("pack", "Inspect the local Git worktree."),
        ("demo", "Try a fictional change without Git."),
        ("mcp", "Serve the review_context MCP tool over stdio."),
    ]:
        cmd = commands.add_parser(name, help=help_text)
        if name != "demo":
            cmd.add_argument(
                "root", type=Path, nargs="?", default=Path.cwd(), help="Git repository"
            )
            cmd.add_argument(
                "--base", default="HEAD", help="Commit to compare with the current working tree"
            )
            cmd.add_argument(
                "--exclude",
                action="append",
                default=[],
                metavar="GLOB",
                help="Omit paths before indexing (repeatable)",
            )
        if name == "pack":
            cmd.add_argument(
                "--untracked",
                action="store_true",
                help="Also consider untracked, non-ignored files",
            )
        if name != "mcp":
            cmd.add_argument(
                "-q",
                "--query",
                default=QUERY if name == "demo" else "",
                help="Question or review goal",
            )
            cmd.add_argument("-b", "--budget", type=int, default=770 if name == "demo" else 4096)
            cmd.add_argument(
                "--encoding",
                choices=["estimate", "bytes", "cl100k_base", "o200k_base"],
                default="estimate",
            )
            cmd.add_argument(
                "--focus",
                action="append",
                default=[],
                metavar="FILE",
                help="Boost a repository-relative path (repeatable)",
            )
            cmd.add_argument(
                "--pin",
                action="append",
                default=[],
                metavar="FILE",
                help="Require at least one variant of this file (repeatable)",
            )
            cmd.add_argument("-o", "--out", type=Path, help="Write Markdown. Defaults to stdout.")
            cmd.add_argument(
                "--require-patches",
                action="store_true",
                help="Require the diff for every changed file in the eligible scan.",
            )
            cmd.add_argument(
                "--manifest", type=Path, help="Write JSON selection metadata without source blocks."
            )
            cmd.add_argument(
                "--html",
                type=Path,
                help="Write a local interactive report, including unselected candidates.",
            )
            cmd.add_argument(
                "--force", action="store_true", help="Allow replacement of existing output files."
            )
            cmd.add_argument("--quiet", action="store_true", help="Suppress stderr summary.")
    return p


def _write(outputs: list[tuple[Path, str]], force: bool) -> None:
    paths = [p.resolve() for p, _ in outputs]
    if len(paths) != len(set(paths)):
        raise InputError("Each output requires a different path.")
    for path, _ in outputs:
        if path.is_symlink() or (path.exists() and (not force or not path.is_file())):
            raise InputError(f"Refusing to overwrite {path}. Choose a new file or use --force.")
        if not path.parent.is_dir():
            raise InputError(f"Create the output directory first: {path.parent}")
    for path, content in outputs:
        with path.open("wb" if force else "xb") as f:
            f.write(content.encode("utf-8"))


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "mcp":
            from .mcp import serve

            serve(args.root.resolve(), args.base, tuple(args.exclude))
            return 0
        is_demo = args.command == "demo"
        ws = (
            demo()
            if is_demo
            else read_workspace(
                args.root,
                args.base,
                args.untracked,
                tuple(args.exclude),
                tuple(args.pin + args.focus),
            )
        )
        pack = build(
            ws,
            args.query,
            args.budget,
            args.encoding,
            tuple(args.focus),
            tuple(args.pin),
            args.require_patches,
        )
        outputs = []
        if args.out:
            outputs.append((args.out, pack.markdown))
        if args.manifest:
            outputs.append(
                (args.manifest, json.dumps(pack.manifest(), indent=2, ensure_ascii=False) + "\n")
            )
        if args.html:
            outputs.append((args.html, report(pack, is_demo)))
        _write(outputs, args.force)
        if not args.out:
            sys.stdout.buffer.write(pack.markdown.encode("utf-8"))
        if not args.quiet:
            kept = sum(i >= 0 for i in pack.selection)
            print(
                f"{kept}/{pack.scanned} files | {pack.patch_count}/{pack.changed_files} eligible patches | {pack.used}/{pack.budget} ({pack.encoding}) | "
                f"{pack.redactions} masks in scan. Inspect before sharing.",
                file=sys.stderr,
            )
            if pack.patch_count != pack.changed_files:
                print(
                    "Some eligible changes lack a full diff. Try --require-patches.",
                    file=sys.stderr,
                )
            if pack.skipped:
                print(
                    "Skipped: " + ", ".join(f"{k} ({n})" for k, n in pack.skipped.items()),
                    file=sys.stderr,
                )
            if args.html:
                print(
                    "Keep the HTML private. It includes unselected source variants.",
                    file=sys.stderr,
                )
        return 0
    except BrokenPipeError:
        sys.stdout = None
        return 0
    except (OSError, InputError, UnicodeError) as exc:
        print(f"hunkloom: {exc}", file=sys.stderr)
        return 2
