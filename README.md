# Hunkloom

**Give your coding assistant the change, the caller and the test that can prove it wrong.**

[**Try the live workspace →**](https://cybom.github.io/hunkloom/) · [简体中文](README.zh-CN.md) · [Download the offline demo](https://github.com/cybom/hunkloom/raw/refs/heads/main/docs/index.html) · [Planner design](docs/planner.md) · [MIT](LICENSE)

Hunkloom builds one review prompt within a fixed context budget. It follows imports from a Git change, ranks nearby evidence and chooses between patches, numbered source, matching lines and outlines. Inspect each choice before copying anything. No API key or runtime dependency beyond Python and Git.

[![Interactive review of a train ticket cutoff, with a budget breakdown, selected files and patch preview](docs/workspace.png)](https://cybom.github.io/hunkloom/)

## Try the boundary case

Use Python 3.10+. The fictional example runs offline with the standard library.

```sh
git clone https://github.com/cybom/hunkloom.git
cd hunkloom
python -m hunkloom demo --html review.pack.html --out review.pack.md
```

Open `review.pack.html`. A change from `>=` to `>` quietly rejects a ticket at **exactly** 24 hours. The test still allows it. The written policy explains which side is right. Lower the budget and press **Refit**, then compare the evidence in **Prompt**.

## Review your repository

```sh
python -m pip install .
hunkloom pack /path/to/repo --base HEAD --budget 4000 --query "Check the refund boundary" --out review.pack.md --html review.pack.html
```

The base can be a commit, branch or revision such as `HEAD~1`. The comparison ends at the current worktree, including staged and unstaged changes. A clean checkout needs a matching `--query`, a `--focus` path or an earlier base.

| Goal | Option |
| --- | --- |
| Require a unified diff of every eligible change | `--require-patches`, fails if the budget or variant limits cannot fit them |
| Require a file, accepting a compact variant | `--pin src/main.py` |
| Boost relevance without requiring inclusion | `--focus tests/test_main.py` |
| Include non-ignored untracked work | `--untracked` |
| Keep paths out of the scan | `--exclude 'internal/*'`, repeatable shell-style glob |
| Save paths, reason chains and costs without source blocks | `--manifest review.pack.json` |
| Use a strict UTF-8 byte cap | `--encoding bytes --budget 12000` |
| Replace existing output files | `--force` |

Paths use `/` relative to the Git root. With no `--out`, Markdown goes to stdout. Diagnostics go to stderr. Exit code `2` indicates unusable input, an infeasible pack or a write failure.

## Token accounting

The default mode **estimates** code size and charges for instructions, headings, fences and line numbers. For actual counts under a specific encoding, install the optional extra from this checkout.

```sh
python -m pip install ".[tokens]"
hunkloom pack /path/to/repo --encoding o200k_base --budget 6000 --pin src/main.py
```

Also supports `cl100k_base`. The tokenizer may download a vocabulary on its first run. The CLI re-counts the complete Markdown. Edited HTML previews sum individual tokenized sections for these two encodings. Leave headroom for chat formatting and the model's answer.

## Connect an MCP client

After installation, merge this entry into your client's server configuration. Use an absolute path to a trusted Git checkout. The read-only `review_context` tool accepts `query`, `budget` and `focus`. The process fixes the repository, revision and exclusions.

```json
{
  "mcpServers": {
    "hunkloom": {
      "command": "hunkloom",
      "args": ["mcp", "/absolute/repo", "--exclude", "private/*"]
    }
  }
}
```

The server implements a small [MCP stdio](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports) subset for protocol version `2025-06-18`. Calling the tool exposes the selected text to the client, which may forward it to its model.

## What leaves the machine?

Hunkloom does not call a model or upload source. **Keep the HTML report private.** It contains unselected variants too. Even a manifest includes file names and the query. Check the exact Markdown before sharing. Pattern masking can miss secrets and can also replace ordinary assignments. Local Git settings and attributes are trusted. Only run against trusted checkouts.

Python imports use the AST. Relative JavaScript and TypeScript imports use a lexical resolver. Aliases, dynamic imports and complex build systems can yield missing or misleading edges. Other text files participate through changes and query matches. See [limits and scoring](docs/planner.md).

## Development

```sh
python -m unittest discover -s tests -v
python -m hunkloom demo --html docs/index.html --out review.pack.md --force
```

Tests exercise real Git worktrees, MCP messages, filtering, Unicode, rendering and randomized comparisons of the planner with exhaustive search.

[Aider's repository map](https://aider.chat/docs/repomap.html) motivated following imports. [Repomix's budget discussion](https://github.com/yamadashy/repomix/issues/1616) motivated a visible allocation step. The implementation, workspace and fixtures are original.
