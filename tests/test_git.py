import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from hunkloom.source import InputError, read_workspace


class WorktreeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Example")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "core.autocrlf", "false")
        self.git("config", "commit.gpgsign", "false")
        self.write("app.py", "def result():\n    return 1\n")
        self.write("gone.py", "old\n")
        self.write(".gitignore", "ignored.py\n")
        self.write("密码.md", "示例\n")
        self.write("private-key.json", "{}")
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")

    def git(self, *args):
        return subprocess.run(
            ["git", "-C", str(self.root), *args], capture_output=True, check=True
        ).stdout

    def write(self, name, text):
        (self.root / name).write_text(text, encoding="utf-8")

    def cli(self, *args, stdin=b""):
        return subprocess.run(
            [sys.executable, "-m", "hunkloom", *map(str, args)],
            capture_output=True,
            input=stdin,
            check=False,
        )

    def test_staged_deleted_and_untracked(self):
        self.write("app.py", "return_value = 2\n")
        self.git("add", "app.py")
        (self.root / "gone.py").unlink()
        self.write("new file.md", "hello")
        self.write("ignored.py", "ignore")
        ws = read_workspace(self.root)
        self.assertEqual(ws.files["app.py"].state, "modified")
        self.assertIn("return 1", ws.files["app.py"].before)
        self.assertEqual(ws.files["gone.py"].state, "deleted")
        self.assertNotIn("new file.md", ws.files)
        self.assertNotIn("private-key.json", ws.files)
        ws = read_workspace(self.root, untracked=True)
        self.assertEqual(ws.files["new file.md"].state, "added")
        self.assertNotIn("ignored.py", ws.files)
        self.assertEqual(ws.files["密码.md"].body, "示例\n")

    def test_rename_is_delete_plus_add(self):
        self.git("mv", "app.py", "new app.py")
        ws = read_workspace(self.root)
        self.assertEqual(ws.files["app.py"].state, "deleted")
        self.assertEqual(ws.files["new app.py"].state, "added")

    def test_binary_and_user_exclusion(self):
        (self.root / "binary.js").write_bytes(b"abc\0")
        ws = read_workspace(self.root, untracked=True, exclude=("app.*",))
        self.assertNotIn("app.py", ws.files)
        self.assertNotIn("binary.js", ws.files)

    def test_link_is_skipped(self):
        try:
            (self.root / "alias.py").symlink_to(self.root / "app.py")
        except OSError:
            self.skipTest("Symlinks unavailable on this host")
        self.assertNotIn("alias.py", read_workspace(self.root, untracked=True).files)

    def test_base_relative_to_worktree(self):
        self.write("app.py", "print(3)\n")
        self.git("commit", "-qam", "second")
        self.assertEqual(read_workspace(self.root, "HEAD~1").files["app.py"].state, "modified")
        with self.assertRaises(InputError):
            read_workspace(self.root, "--help")

    def test_cli_writes_utf8_and_refuses_overwrite(self):
        self.write("app.py", "print('火车')\n")
        file = self.root / "pack.md"
        manifest = self.root / "manifest.json"
        run = self.cli(
            "pack", self.root, "--out", file, "--manifest", manifest, "--encoding", "bytes"
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(manifest.read_bytes())["used"], len(file.read_bytes()))
        self.assertIn("火车", file.read_text(encoding="utf-8"))
        self.assertEqual(self.cli("pack", self.root, "--out", file).returncode, 2)

    def test_mcp_session(self):
        self.write("app.py", "print('ok')\n")
        sequence = [
            {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"method": "notifications/initialized"},
            {"id": 2, "method": "tools/list"},
            {
                "id": 3,
                "method": "tools/call",
                "params": {"name": "review_context", "arguments": {}},
            },
            {
                "id": 4,
                "method": "tools/call",
                "params": {"name": "review_context", "arguments": {"root": "/"}},
            },
            {"id": 5, "method": "ping"},
        ]
        stdin = "".join(json.dumps({"jsonrpc": "2.0", **msg}) + "\n" for msg in sequence)
        run = self.cli("mcp", self.root, stdin=stdin.encode())
        self.assertEqual(run.returncode, 0, run.stderr)
        records = [json.loads(line)["result"] for line in run.stdout.splitlines()]
        self.assertEqual(len(records), 5)
        self.assertEqual(records[1]["tools"][0]["name"], "review_context")
        self.assertIn("app.py", records[2]["content"][0]["text"])
        self.assertTrue(records[3]["isError"])
        self.assertEqual(records[4], {})
