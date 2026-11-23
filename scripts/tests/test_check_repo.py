import io
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

import check_repo as cr  # noqa: E402


class CheckRepoTests(unittest.TestCase):
    def _write(self, root: pathlib.Path, rel: str, content: str) -> pathlib.Path:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return p

    def _run_check(self, root: pathlib.Path):
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "stdout", stdout), mock.patch.object(sys, "stderr", stderr):
            code = cr.check_repo(skip_tests=True, root=root)
        return code, stdout.getvalue(), stderr.getvalue()

    def _valid_repo(self, td: str) -> pathlib.Path:
        root = pathlib.Path(td)
        self._write(root, "README.md", "| [`demo`](skills/demo/SKILL.md) | Demo skill |\n")
        self._write(
            root,
            "skills/demo/SKILL.md",
            "---\n"
            "name: demo\n"
            "description: Validates demo behavior. Use when the user asks for a demo.\n"
            "allowed-tools: Read\n"
            "---\n\n"
            "See [REFERENCE.md](REFERENCE.md#deep-dive).\n",
        )
        self._write(root, "skills/demo/REFERENCE.md", "# Ref\n\n## Deep dive\n\nDetails.\n")
        return root

    def test_valid_minimal_repo_passes(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._valid_repo(td)
            code, out, err = self._run_check(root)
            self.assertEqual(code, 0, err)
            self.assertIn("OK: 1 skills", out)

    def test_frontmatter_handles_crlf_block_scalars_and_empty_allowed_tools(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._valid_repo(td)
            # Valid CRLF + folded block scalar >-.
            (root / "skills/demo/SKILL.md").write_bytes(
                b"---\r\n"
                b"name: demo\r\n"
                b"description: >-\r\n"
                b"  Validates demo behavior.\r\n"
                b"  Use when the user asks.\r\n"
                b"allowed-tools: Read Grep\r\n"
                b"---\r\n"
            )
            code, _, err = self._run_check(root)
            self.assertEqual(code, 0, err)

            # Empty folded scalar and empty allowed-tools must both fail.
            self._write(
                root,
                "skills/demo/SKILL.md",
                "---\nname: demo\ndescription: >\nallowed-tools:\n---\n",
            )
            code, _, err = self._run_check(root)
            self.assertEqual(code, 1)
            self.assertIn("empty description", err)
            self.assertIn("missing or empty allowed-tools", err)

    def test_second_person_detection_and_quoted_utterances(self):
        for bad in (
            "Helps you.",
            "Helps you, the developer.",
            "Use when you've finished.",
            "Checks your config.",
            "I run checks.",
            "Uses I'm ready.",
        ):
            with self.subTest(bad=bad):
                self.assertIsNotNone(cr.SECOND_PERSON_RE.search(cr.strip_quoted(bad)))

        for ok in (
            'Runs checks. Use when the user says "fix my config" or \'check your build\'.',
            "Checks Section I overview and user's config.",
        ):
            with self.subTest(ok=ok):
                self.assertIsNone(cr.SECOND_PERSON_RE.search(cr.strip_quoted(ok)))

    def test_links_validate_anchors_reject_traversal_and_ignore_fences(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._valid_repo(td)
            # 4-backtick outer fence containing a 3-backtick block + tilde fence + link title.
            self._write(
                root,
                "skills/demo/SKILL.md",
                "---\nname: demo\ndescription: Checks links.\nallowed-tools: Read\n---\n\n"
                "````md\n```md\n[ignored](DOES-NOT-EXIST.md)\n```\n````\n\n"
                "~~~\n[also ignored](NOPE.md)\n~~~\n\n"
                'Valid titled link: [ref](REFERENCE.md#deep-dive "Title").\n',
            )
            code, _, err = self._run_check(root)
            self.assertEqual(code, 0, err)

            # Broken anchor fails.
            self._write(
                root,
                "skills/demo/SKILL.md",
                "---\nname: demo\ndescription: Checks links.\nallowed-tools: Read\n---\n"
                "[bad anchor](REFERENCE.md#missing-heading)\n",
            )
            code, _, err = self._run_check(root)
            self.assertEqual(code, 1)
            self.assertIn("broken anchor", err)

            # Repo-escaping traversal fails even if target exists on host.
            self._write(
                root,
                "skills/demo/SKILL.md",
                "---\nname: demo\ndescription: Checks links.\nallowed-tools: Read\n---\n"
                "[escape](../../../../etc/hosts)\n",
            )
            code, _, err = self._run_check(root)
            self.assertEqual(code, 1)
            self.assertIn("link escapes repository", err)

    def test_duplicate_readme_entries_fail(self):
        with tempfile.TemporaryDirectory() as td:
            root = self._valid_repo(td)
            self._write(
                root,
                "README.md",
                "| [`demo`](skills/demo/SKILL.md) | One |\n"
                "| [`demo`](skills/demo/SKILL.md) | Two |\n",
            )
            code, _, err = self._run_check(root)
            self.assertEqual(code, 1)
            self.assertIn("duplicate skills listed in README.md: demo", err)


if __name__ == "__main__":
    unittest.main()
