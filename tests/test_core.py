import itertools
import json
import random
import unittest

from hunkloom.cli import report
from hunkloom.demo import demo, sample
from hunkloom.index import analyze, rank
from hunkloom.pack import Candidate, Counter, Option, build, select
from hunkloom.source import InputError, Workspace, make_source, scrub, skip_reason


def workspace(contents):
    return Workspace({k: make_source(k, v, v) for k, v in contents.items()}, "testing")


class SelectionTests(unittest.TestCase):
    def test_solver_matches_exhaustive_search(self):
        rng = random.Random(61)
        for _ in range(150):
            groups = []
            for i in range(rng.randint(1, 5)):
                options = [
                    Option("kind", rng.randint(1, 50), rng.randint(1, 250), "")
                    for _ in range(rng.randint(1, 4))
                ]
                groups.append(
                    Candidate(str(i), "", 0, [], [], [], [], 0, rng.random() < 0.2, options)
                )
            cap = rng.randint(10, 160)
            indices = [range(0 if g.pinned else -1, len(g.options)) for g in groups]

            def total(solution, prop, groups=groups):
                return sum(getattr(g.options[n], prop) for g, n in zip(groups, solution) if n != -1)

            best = max(
                (total(s, "value") for s in itertools.product(*indices) if total(s, "cost") <= cap),
                default=None,
            )
            if best is None:
                with self.assertRaises(InputError):
                    select(groups, cap)
            else:
                result = select(groups, cap)
                self.assertLessEqual(total(result, "cost"), cap)
                self.assertEqual(total(result, "value"), best)
                self.assertTrue(all(n >= 0 for g, n in zip(groups, result) if g.pinned))

    def test_quantization_keeps_pins_feasible(self):
        groups = [
            Candidate(
                "path",
                "",
                0,
                [],
                [],
                [],
                [],
                0,
                True,
                [Option("outline", 5001, 10, ""), Option("source", 12001, 20, "")],
            )
            for _ in range(7)
        ]
        self.assertEqual(select(groups, 35007), [0] * 7)
        result = select(groups, 50123)
        self.assertEqual(result.count(1), 2)

    def test_estimate_and_byte_limits(self):
        for units in ("bytes", "estimate"):
            measure = Counter(units)
            for budget in (400, 550, 810, 2024, 10000):
                plan = build(demo(), "退票变更 cancellation cutoff", budget, units)
                self.assertEqual(measure(plan.markdown), plan.used)
                self.assertLessEqual(plan.used, budget)

    def test_pin_is_mandatory(self):
        plan = build(demo(), budget=280, pins=("booking/ledger.py",))
        self.assertIn("booking/ledger.py", plan.markdown)
        with self.assertRaises(InputError):
            build(demo(), budget=64, pins=("booking/window.py",))
        with self.assertRaises(InputError):
            build(demo(), pins=("../../ignored.py",))

    def test_require_patches_never_silently_drops_changes(self):
        ws = demo()
        ws.files["extra.py"] = make_source("extra.py", "flag = True", "flag = False")
        full = build(ws, require_patches=True)
        self.assertEqual(full.patch_count, 2)
        self.assertEqual(full.changed_files, 2)
        with self.assertRaises(InputError):
            build(ws, budget=148, require_patches=True)

    def test_demo_keeps_failure_and_contract(self):
        content = sample().markdown
        self.assertIn("return remaining > NOTICE", content)
        self.assertIn("test_exact_boundary_is_inclusive", content)
        self.assertIn("including exactly 24", content)
        self.assertNotIn("setup.md", content)
        self.assertEqual(content, sample().markdown)

    def test_empty_repo_or_clean_requires_signal(self):
        for ws in (workspace({}), workspace({"x.py": "pass\n"})):
            with self.assertRaises(InputError):
                build(ws)

    def test_query_is_a_seed_for_clean_worktree(self):
        ws = workspace({"notes.md": "退款条件说明", "file.py": "print(1)"})
        self.assertIn("notes.md", build(ws, query="退款条件").markdown)

    def test_changed_only_patch_for_deletion(self):
        src = make_source("removed.py", None, "def gone():\n    return 1")
        plan = build(Workspace({src.path: src}, "test"))
        self.assertIn("-def gone", plan.markdown)
        self.assertIn("No newline", plan.markdown)
        self.assertEqual(len(plan.candidates[0].options), 1)

    def test_invalid_inputs(self):
        for args in ({"budget": -1}, {"query": "a" * 2001}, {"pins": ("a",) * 33}):
            with self.assertRaises(InputError):
                build(demo(), **args)

    def test_manifest_does_not_include_blocks(self):
        data = json.dumps(sample().manifest())
        self.assertNotIn("block", data)
        self.assertNotIn("def can_cancel", data)

    def test_html_embeds_data_as_inert_json(self):
        attack = "</script><script>alert(1)</script>"
        ws = workspace({"notes.md": attack + "\n~~~\n"})
        plan = build(ws, query=attack, focus=("notes.md",))
        doc = report(plan)
        self.assertNotIn(attack, doc)
        self.assertIn("\\u003c/script>", doc)
        self.assertIn("~~~~md", plan.markdown)


class GraphTests(unittest.TestCase):
    def test_python_relative_and_src_layout(self):
        ws = workspace(
            {
                "src/pkg/task.py": "from .helpers import call\nfrom ..app import core\n",
                "src/pkg/helpers.py": "def call(): pass",
                "src/app/core.py": "pass",
                "tests/test_task.py": "import pkg.task",
            }
        )
        graph, _ = analyze(ws)
        self.assertEqual(graph["src/pkg/task.py"], {"src/pkg/helpers.py", "src/app/core.py"})
        self.assertEqual(graph["tests/test_task.py"], {"src/pkg/task.py"})

    def test_js_resolution_and_cycles(self):
        ws = workspace(
            {
                "app/start.ts": "import {x} from './lib'; require('./opts.js')",
                "app/lib/index.ts": "export {run} from '../start'",
                "app/opts.ts": "const flag=true",
                "other.js": "import xx from 'package'",
            }
        )
        ranked, graph = rank(ws, ("app/start.ts",), "")
        self.assertEqual(graph["app/start.ts"], {"app/lib/index.ts", "app/opts.ts"})
        self.assertEqual(len(ranked), 3)

    def test_caller_trail_and_test_label(self):
        ranks, _ = rank(demo(), (), "")
        item = next(r for r in ranks if r.path == "tests/test_refunds.py")
        self.assertEqual(item.trail, ["booking/window.py", "booking/refunds.py", item.path])
        self.assertTrue(item.is_test)

    def test_invalid_python_yields_lexical_fallback(self):
        ws = workspace({"file.py": "def broken(\n"})
        self.assertEqual(analyze(ws)[1]["file.py"], [1])


class PrivacyTests(unittest.TestCase):
    def test_paths(self):
        for name in (
            ".env",
            "secrets/settings.py",
            "private-key.json",
            "dist/app.js",
            "a.lock",
            "a.min.js",
            "../x.py",
            "image.png",
            "s\tr.py",
        ):
            self.assertIsNotNone(skip_reason(name, ()))
        self.assertEqual(skip_reason("test/a.py", ("test/*",)), "excluded")
        self.assertIsNone(skip_reason("src/user.py", ()))

    def test_scrub_preserves_line_numbers(self):
        content = (
            'password = "internal-only"\n{"api_key": "not-real"}\n'
            "-----BEGIN PRIVATE KEY-----\na\nb\n-----END PRIVATE KEY-----\n"
            "https://anon:fake@example.invalid\nBearer something123"
        )
        masked, n = scrub(content)
        self.assertGreaterEqual(n, 5)
        self.assertEqual(masked.count("\n"), content.count("\n"))
        for fragment in ("internal-only", "not-real", "PRIVATE KEY", "anon:", "something123"):
            self.assertNotIn(fragment, masked)

    def test_old_revision_and_query_are_scrubbed(self):
        source = make_source("app.py", "print(1)", "password = 'old-value'\n")
        plan = build(Workspace({"app.py": source}, "demo"), query="api_key=unpublished")
        for needle in ("old-value", "unpublished"):
            self.assertNotIn(needle, report(plan))
