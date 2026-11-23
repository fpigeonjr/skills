import http.client
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

SCRIPT_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

import copilot_models as cm  # noqa: E402


def _make_model(
    mid="gpt-5",
    *,
    vendor="openai",
    category="powerful",
    picker=True,
    preview=False,
    policy="enabled",
    tool_calls=True,
    context=200_000,
    max_prompt=128_000,
    max_output=16_000,
    efforts=None,
    warning=None,
):
    m = {
        "id": mid,
        "vendor": vendor,
        "model_picker_category": category,
        "model_picker_enabled": picker,
        "preview": preview,
        "policy": {"state": policy} if policy is not None else {},
        "capabilities": {
            "type": "chat",
            "limits": {
                "max_context_window_tokens": context,
                "max_prompt_tokens": max_prompt,
                "max_output_tokens": max_output,
            },
            "supports": {
                "tool_calls": tool_calls,
                "reasoning_effort": efforts if efforts is not None else ["low", "medium", "high"],
            },
        },
    }
    if warning is not None:
        m["warning_message"] = warning
    return m


class _FakeHTTPResponse:
    """Minimal http.client.HTTPResponse-compatible stub for urllib's real HTTPSHandler."""

    def __init__(self, status=200, reason="OK", body=b"", headers=None):
        self.status = status
        self.code = status
        self.reason = reason
        self._body = io.BytesIO(body)
        self.headers = http.client.HTTPMessage()
        for k, v in (headers or {}).items():
            self.headers[k] = v
        self.msg = self.headers

    def read(self, amt=None):
        return self._body.read(amt)

    def readline(self, limit=-1):
        return self._body.readline(limit)

    def close(self):
        self._body.close()

    def isclosed(self):
        return self._body.closed

    def getheaders(self):
        return list(self.headers.items())

    def getheader(self, name, default=None):
        return self.headers.get(name, default)

    def info(self):
        return self.headers

    def getcode(self):
        return self.status

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False


def _make_fake_https_conn(responses, requests_seen):
    """Build a fake HTTPSConnection class that records outbound requests at the transport boundary."""

    class FakeHTTPSConnection(http.client.HTTPSConnection):
        def __init__(self, host, timeout=None, context=None, **kwargs):
            self.host = host
            self.timeout = timeout
            self.sock = None

        def connect(self):
            pass

        def set_debuglevel(self, level):
            pass

        def request(self, method, url, body=None, headers=None, **kwargs):
            requests_seen.append({"host": self.host, "method": method, "url": url, "headers": dict(headers or {})})

        def getresponse(self):
            resp = responses.pop(0)
            if isinstance(resp, Exception):
                raise resp
            return resp

        def close(self):
            pass

    return FakeHTTPSConnection


def _json_response(payload, status=200):
    return _FakeHTTPResponse(
        status=status,
        reason="OK" if status == 200 else "Error",
        body=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )


class CopilotModelsCliTests(unittest.TestCase):
    def _setup_agent_dir(
        self,
        td,
        *,
        token="tid=SECRET_TOKEN_NEVER_PRINT;exp=9999999999",
        expires=None,
        available_ids=("gpt-5",),
        cache_models=None,
        models_json=None,
        models_mode=0o640,
    ):
        agent_dir = Path(td)
        auth_entry = {}
        if token is not None:
            auth_entry["access"] = token
        if expires is not None:
            auth_entry["expires"] = expires
        if available_ids is not None:
            auth_entry["availableModelIds"] = list(available_ids)
        (agent_dir / "auth.json").write_text(json.dumps({"github-copilot": auth_entry}), encoding="utf-8")

        if cache_models is None:
            cache_models = [
                {
                    "id": "gpt-5",
                    "contextWindow": 200_000,
                    "maxTokens": 32_000,
                    "reasoning": True,
                    "thinkingLevelMap": {"minimal": None, "high": "high", "xhigh": "xhigh"},
                    "cost": {"input": 1.0, "output": 4.0},
                }
            ]
        if cache_models is not False:
            (agent_dir / "models-store.json").write_text(
                json.dumps({"github-copilot": {"models": cache_models}}),
                encoding="utf-8",
            )
        if models_json is not None:
            p = agent_dir / "models.json"
            p.write_text(models_json if isinstance(models_json, str) else json.dumps(models_json), encoding="utf-8")
            os.chmod(p, models_mode)
        return agent_dir

    def _run_cli(
        self,
        argv,
        responses,
        *,
        pi_models=("gpt-5",),
        pi_which="/usr/local/bin/pi",
        pi_returncode=0,
        pi_raises=None,
    ):
        requests_seen = []
        fake_conn = _make_fake_https_conn(list(responses), requests_seen)
        pi_calls = []

        def fake_subprocess_run(cmd, *, capture_output, text, timeout, env):
            pi_calls.append({"cmd": cmd, "agent_dir": env.get("PI_CODING_AGENT_DIR")})
            if pi_raises is not None:
                raise pi_raises
            out = "\n".join(f"github-copilot {mid}" for mid in (pi_models or ()))
            return subprocess.CompletedProcess(cmd, pi_returncode, stdout=out, stderr="")

        stdout, stderr = io.StringIO(), io.StringIO()
        code = 0
        with (
            mock.patch.object(sys, "argv", ["copilot_models.py", *argv]),
            mock.patch.object(sys, "stdout", stdout),
            mock.patch.object(sys, "stderr", stderr),
            mock.patch.object(http.client, "HTTPSConnection", fake_conn),
            mock.patch.object(cm.shutil, "which", return_value=pi_which),
            mock.patch.object(cm.subprocess, "run", side_effect=fake_subprocess_run),
        ):
            try:
                cm.main()
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 1
        return code, stdout.getvalue(), stderr.getvalue(), requests_seen, pi_calls

    def test_host_resolution_allowlist_and_rejection_without_token_leak(self):
        # Default host and proxy. -> api. rewrite + explicit --allow-host
        with tempfile.TemporaryDirectory() as td:
            agent_dir = self._setup_agent_dir(
                td, token="tid=SECRET_TOKEN_XYZ;proxy-ep=proxy.business.githubcopilot.com"
            )
            code, out, err, reqs, pi_calls = self._run_cli(
                ["--agent-dir", str(agent_dir), "--json"],
                [_json_response({"data": [_make_model("gpt-5")]})],
            )
            self.assertEqual(code, 0, err)
            self.assertEqual(reqs[0]["host"], "api.business.githubcopilot.com")
            self.assertEqual(reqs[0]["url"], "/models")
            self.assertEqual(reqs[0]["headers"].get("Authorization"), "Bearer tid=SECRET_TOKEN_XYZ;proxy-ep=proxy.business.githubcopilot.com")
            self.assertEqual(pi_calls[0]["agent_dir"], str(agent_dir))
            self.assertNotIn("SECRET_TOKEN_XYZ", out + err)

        # Explicitly allowlisted enterprise host succeeds; without --allow-host it exits 2
        with tempfile.TemporaryDirectory() as td:
            agent_dir = self._setup_agent_dir(td, token="tid=SECRET_TOKEN_XYZ;proxy-ep=api.enterprise.example.com")
            code, out, err, reqs, _ = self._run_cli(["--agent-dir", str(agent_dir), "--json"], [])
            self.assertEqual(code, 2)
            self.assertEqual(reqs, [])
            self.assertNotIn("SECRET_TOKEN_XYZ", out + err)
            self.assertNotIn("tid=", out + err)

            code, out, err, reqs, _ = self._run_cli(
                ["--agent-dir", str(agent_dir), "--allow-host", "api.enterprise.example.com", "--json"],
                [_json_response({"data": [_make_model("gpt-5")]})],
            )
            self.assertEqual(code, 0, err)
            self.assertEqual(reqs[0]["host"], "api.enterprise.example.com")

        # Malformed proxy-ep rejected before any network request and never leaks token
        for bad_ep in (
            "proxy.githubcopilot.com/steal",
            "api.individual.githubcopilot.com:443",
            "not a host",
        ):
            with self.subTest(bad_ep=bad_ep), tempfile.TemporaryDirectory() as td:
                agent_dir = self._setup_agent_dir(td, token=f"tid=SECRET_TOKEN_XYZ;proxy-ep={bad_ep}")
                code, out, err, reqs, _ = self._run_cli(["--agent-dir", str(agent_dir)], [])
                self.assertEqual(code, 2)
                self.assertEqual(reqs, [])
                self.assertNotIn("SECRET_TOKEN_XYZ", out + err)
                self.assertNotIn("tid=", out + err)

    def test_token_validation_and_redirect_refusal_at_transport_boundary(self):
        secret = "tid=SUPER_SECRET_COPILOT_TOKEN_999"
        bad_auth_cases = [
            ("", None),
            (f"{secret}\r\nX-Injected: 1", None),
            (secret, int(time.time()) - 60),
            (secret, int((time.time() - 60) * 1000)),
        ]
        for tok, exp in bad_auth_cases:
            with self.subTest(tok=tok, exp=exp), tempfile.TemporaryDirectory() as td:
                agent_dir = self._setup_agent_dir(td, token=tok, expires=exp)
                code, out, err, reqs, _ = self._run_cli(["--agent-dir", str(agent_dir)], [])
                self.assertEqual(code, 2)
                self.assertEqual(reqs, [])
                self.assertNotIn("SUPER_SECRET_COPILOT_TOKEN_999", out + err)

        # Real 302 redirect through urllib's actual opener + NoRedirect must stop on first request!
        with tempfile.TemporaryDirectory() as td:
            agent_dir = self._setup_agent_dir(td, token=secret)
            redirect_resp = _FakeHTTPResponse(
                status=302,
                reason="Found",
                headers={"Location": "https://evil.example.com/steal"},
            )
            code, out, err, reqs, _ = self._run_cli(["--agent-dir", str(agent_dir)], [redirect_resp])
            self.assertEqual(code, 3)
            self.assertEqual(len(reqs), 1, "redirect must never issue a second request")
            self.assertIn("HTTP 302", err)
            self.assertNotIn("SUPER_SECRET_COPILOT_TOKEN_999", out + err)

        # HTTP 401/403 -> exit 2; 500 -> exit 3; token never leaked
        for status, expected_code in ((401, 2), (403, 2), (500, 3)):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as td:
                agent_dir = self._setup_agent_dir(td, token=secret)
                resp = _FakeHTTPResponse(status=status, reason="Err", body=b"bad")
                code, out, err, _, _ = self._run_cli(["--agent-dir", str(agent_dir)], [resp])
                self.assertEqual(code, expected_code)
                self.assertNotIn("SUPER_SECRET_COPILOT_TOKEN_999", out + err)

    def test_availability_rules_markdown_output_and_check_refs(self):
        live = [
            _make_model("gpt-5", efforts=["low", "medium", "high"], warning="1x premium"),
            _make_model("gpt-5-preview", preview=True, efforts=["medium"]),
            _make_model("no-tools", tool_calls=False),
            _make_model("disabled-m", policy="disabled"),
            _make_model("new-live", efforts=["medium"]),
            _make_model("uncached-m", efforts=["high"]),
        ]
        cache_models = [
            {
                "id": "gpt-5",
                "contextWindow": 200_000,
                "maxTokens": 32_000,
                "reasoning": True,
                "thinkingLevelMap": {"minimal": None, "high": "high", "xhigh": "xhigh"},
                "cost": {"input": 1.0, "output": 2.0},
            },
            {"id": "gpt-5-preview", "reasoning": False, "cost": {"input": 0.5, "output": 1.0}},
        ]
        with tempfile.TemporaryDirectory() as td:
            agent_dir = self._setup_agent_dir(
                td,
                available_ids=("gpt-5", "gpt-5-preview", "uncached-m"),
                cache_models=cache_models,
            )
            # Test default Markdown rendering AND --check CLI output together
            code, out, err, _, _ = self._run_cli(
                [
                    "--agent-dir",
                    str(agent_dir),
                    "--check",
                    "bad ref!",
                    "gpt-5:bogus",
                    "missing-id",
                    "no-tools",
                    "new-live",
                    "github-copilot/gpt-5:minimal",
                    "gpt-5:xhigh",
                    "gpt-5:high",
                    "gpt-5-preview:high",
                    "gpt-5-preview:off",
                    "uncached-m:high",
                ],
                [_json_response({"data": live})],
                pi_models=("gpt-5", "gpt-5-preview", "uncached-m"),
            )
            self.assertEqual(code, 0, err)
            self.assertIn("# Copilot live models:", out)
            self.assertIn("> billing (from API): 1x premium", out)
            self.assertIn("## Drift", out)
            self.assertIn("## Checked refs", out)
            self.assertIn("| bad ref! | BAD-REF", out)
            self.assertIn("| gpt-5:bogus | BAD-REF", out)
            self.assertIn("| missing-id | MISSING", out)
            self.assertIn("| no-tools | UNAVAILABLE (no tool calls)", out)
            self.assertIn("NOT-IN-PI (Pi's saved account availability excludes it", out)
            self.assertIn("| github-copilot/gpt-5:minimal | UNSUPPORTED-THINKING", out)
            self.assertIn("| gpt-5:xhigh | VERIFY-THINKING (Pi sends xhigh", out)
            self.assertIn("| gpt-5:high | ok |", out)
            self.assertIn("| gpt-5-preview:high | UNSUPPORTED-THINKING", out)
            self.assertIn("| gpt-5-preview:off | PREVIEW |", out)
            self.assertIn("| uncached-m:high | VERIFY-THINKING (no cached Pi metadata", out)

        # Individual-host fallback when picker list is empty vs business host returning none
        no_picker = [_make_model("fallback-ok", picker=False, policy="enabled")]
        with tempfile.TemporaryDirectory() as td:
            agent_dir = self._setup_agent_dir(td, token="tid=SECRET;proxy-ep=proxy.individual.githubcopilot.com")
            code, out, err, _, _ = self._run_cli(
                ["--agent-dir", str(agent_dir), "--json"],
                [_json_response({"data": no_picker})],
                pi_models=("fallback-ok",),
            )
            self.assertEqual(code, 0, err)
            self.assertEqual([m["id"] for m in json.loads(out)["models"]], ["fallback-ok"])

        with tempfile.TemporaryDirectory() as td:
            agent_dir = self._setup_agent_dir(td, token="tid=SECRET;proxy-ep=proxy.business.githubcopilot.com")
            code, out, err, _, _ = self._run_cli(
                ["--agent-dir", str(agent_dir), "--json"],
                [_json_response({"data": no_picker})],
                pi_models=(),
            )
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(out)["models"], [])

    def test_pi_registry_error_paths(self):
        live = [_make_model("gpt-5")]
        for label, kwargs, expected_msg in (
            ("missing pi", {"pi_which": None}, "not checked: `pi` not on PATH"),
            ("nonzero exit", {"pi_returncode": 1}, "check failed: `pi --list-models` exited 1"),
            ("subprocess error", {"pi_raises": OSError("boom")}, "check failed: `pi --list-models` did not run"),
        ):
            with self.subTest(label=label), tempfile.TemporaryDirectory() as td:
                agent_dir = self._setup_agent_dir(td)
                code, out, err, _, _ = self._run_cli(
                    ["--agent-dir", str(agent_dir), "--json"],
                    [_json_response({"data": live})],
                    **kwargs,
                )
                self.assertEqual(code, 0, err)
                self.assertEqual(json.loads(out)["drift"]["registry_status"], expected_msg)

    def test_overrides_dry_run_write_symlink_permissions_and_tmp_sweeping(self):
        with tempfile.TemporaryDirectory() as td:
            target_dir = Path(td) / "dotfiles"
            target_dir.mkdir()
            real_models = target_dir / "models.json"
            initial = {
                "providers": {
                    "anthropic": {"apiKey": "!secret-resolver-do-not-echo"},
                    "github-copilot": {
                        "customField": True,
                        "modelOverrides": {
                            "retired-model": {"contextWindow": 64_000},
                            "gpt-5": {"contextWindow": "LEAKY_STRING_DO_NOT_ECHO"},
                        },
                    },
                }
            }
            real_models.write_text(json.dumps(initial), encoding="utf-8")
            os.chmod(real_models, 0o640)

            agent_dir = self._setup_agent_dir(td)
            link_path = agent_dir / "models.json"
            os.symlink(real_models, link_path)

            # Stale (>60s) tmp in target dir should be swept; fresh (<60s) tmp must survive!
            stale_tmp = target_dir / ".models.json.oldstale.tmp"
            stale_tmp.write_text("stale", encoding="utf-8")
            old_ts = time.time() - 3600
            os.utime(stale_tmp, (old_ts, old_ts))
            fresh_tmp = target_dir / ".models.json.fresh.tmp"
            fresh_tmp.write_text("in-flight", encoding="utf-8")

            live = [_make_model("gpt-5", max_prompt=128_000, max_output=16_000)]

            # 1. Dry run
            code, out, err, _, _ = self._run_cli(
                ["--agent-dir", str(agent_dir), "--overrides", "--json"],
                [_json_response({"data": live})],
            )
            self.assertEqual(code, 0, err)
            for secret in ("secret-resolver-do-not-echo", "LEAKY_STRING_DO_NOT_ECHO", "SECRET_TOKEN_NEVER_PRINT"):
                self.assertNotIn(secret, out + err)
            plan = json.loads(out)["overrides"]
            self.assertFalse(plan["written"])
            self.assertEqual(plan["stale_overrides"], ["retired-model"])
            self.assertEqual(
                {c["field"]: c["old"] for c in plan["changes"]},
                {"contextWindow": "invalid", "maxTokens": None},
            )
            pid = plan["plan_id"]

            # 2. Guardrails: --write without --overrides, mismatched PLAN_ID, --no-pi
            code, _, err, _, _ = self._run_cli(["--agent-dir", str(agent_dir), "--write", pid], [])
            self.assertEqual(code, 2)
            self.assertIn("--write requires --overrides", err)

            code, _, err, _, _ = self._run_cli(
                ["--agent-dir", str(agent_dir), "--overrides", "--write", "0000000000000000"],
                [_json_response({"data": live})],
            )
            self.assertEqual(code, 2)
            self.assertIn("plan changed", err)

            code, _, err, _, _ = self._run_cli(
                ["--agent-dir", str(agent_dir), "--no-pi", "--overrides", "--write", pid],
                [_json_response({"data": live})],
            )
            self.assertEqual(code, 2)
            self.assertIn("refusing to write", err)

            # 3. Valid --write updates symlink target atomically, preserves symlink & secrets
            code, out, err, _, _ = self._run_cli(
                ["--agent-dir", str(agent_dir), "--overrides", "--write", pid, "--json"],
                [_json_response({"data": live})],
            )
            self.assertEqual(code, 0, err)
            for secret in ("secret-resolver-do-not-echo", "LEAKY_STRING_DO_NOT_ECHO", "SECRET_TOKEN_NEVER_PRINT"):
                self.assertNotIn(secret, out + err)
            self.assertTrue(json.loads(out)["overrides"]["written"])
            self.assertTrue(link_path.is_symlink())
            self.assertEqual(link_path.resolve(), real_models.resolve())

            updated = json.loads(real_models.read_text(encoding="utf-8"))
            self.assertEqual(updated["providers"]["anthropic"]["apiKey"], "!secret-resolver-do-not-echo")
            self.assertTrue(updated["providers"]["github-copilot"]["customField"])
            self.assertEqual(
                updated["providers"]["github-copilot"]["modelOverrides"]["retired-model"],
                {"contextWindow": 64_000},
            )
            self.assertEqual(
                updated["providers"]["github-copilot"]["modelOverrides"]["gpt-5"],
                {"contextWindow": 128_000, "maxTokens": 16_000},
            )
            self.assertEqual(stat.S_IMODE(real_models.stat().st_mode), 0o640)
            self.assertFalse(stale_tmp.exists())
            self.assertTrue(fresh_tmp.exists())
            self.assertEqual(list(target_dir.glob("*.bak")), [])
            self.assertEqual(list(agent_dir.glob("*.bak")), [])

            # 4. Re-running --write when nothing changed is a clean no-op (written: False)
            code, out, err, _, _ = self._run_cli(
                ["--agent-dir", str(agent_dir), "--overrides", "--json"],
                [_json_response({"data": live})],
            )
            self.assertEqual(code, 0, err)
            noop_pid = json.loads(out)["overrides"]["plan_id"]
            code, out, err, _, _ = self._run_cli(
                ["--agent-dir", str(agent_dir), "--overrides", "--write", noop_pid, "--json"],
                [_json_response({"data": live})],
            )
            self.assertEqual(code, 0, err)
            self.assertFalse(json.loads(out)["overrides"]["written"])

    def test_first_time_models_json_creation_uses_0600_mode(self):
        with tempfile.TemporaryDirectory() as td:
            agent_dir = self._setup_agent_dir(td, models_json=None)
            live = [_make_model("gpt-5", max_prompt=128_000, max_output=16_000)]

            code, out, err, _, _ = self._run_cli(
                ["--agent-dir", str(agent_dir), "--overrides", "--json"],
                [_json_response({"data": live})],
            )
            self.assertEqual(code, 0, err)
            pid = json.loads(out)["overrides"]["plan_id"]

            code, out, err, _, _ = self._run_cli(
                ["--agent-dir", str(agent_dir), "--overrides", "--write", pid, "--json"],
                [_json_response({"data": live})],
            )
            self.assertEqual(code, 0, err)
            created = agent_dir / "models.json"
            self.assertTrue(created.is_file())
            self.assertEqual(stat.S_IMODE(created.stat().st_mode), 0o600)

    def test_structural_and_concurrent_edit_guards(self):
        live = [_make_model("gpt-5", max_prompt=128_000, max_output=16_000)]
        invalid_docs = [
            ("{ // jsonc\n}\n", "not plain JSON"),
            ("[]\n", "top level is not an object"),
        ]
        for raw_doc, expected_err in invalid_docs:
            with self.subTest(expected_err=expected_err), tempfile.TemporaryDirectory() as td:
                agent_dir = self._setup_agent_dir(td, models_json=raw_doc)
                code, _, err, _, _ = self._run_cli(["--agent-dir", str(agent_dir), "--overrides"], [])
                self.assertEqual(code, 2)
                self.assertIn(expected_err, err)

        bad_nested_docs = [
            ({"providers": []}, "providers is not an object"),
            ({"providers": {"github-copilot": []}}, "providers.github-copilot is not an object"),
            ({"providers": {"github-copilot": {"modelOverrides": []}}}, "modelOverrides is not an object"),
            (
                {"providers": {"github-copilot": {"modelOverrides": {"gpt-5": "bad"}}}},
                "override for gpt-5 is not an object",
            ),
        ]
        for doc, expected_err in bad_nested_docs:
            with self.subTest(expected_err=expected_err), tempfile.TemporaryDirectory() as td:
                agent_dir = self._setup_agent_dir(td, models_json=doc)
                code, out, err, _, _ = self._run_cli(
                    ["--agent-dir", str(agent_dir), "--overrides", "--json"],
                    [_json_response({"data": live})],
                )
                self.assertEqual(code, 0, err)
                pid = json.loads(out)["overrides"]["plan_id"]
                code, _, err, _, _ = self._run_cli(
                    ["--agent-dir", str(agent_dir), "--overrides", "--write", pid],
                    [_json_response({"data": live})],
                )
                self.assertEqual(code, 2)
                self.assertIn(expected_err, err)

        # Concurrent modification after dry-run review changes PLAN_ID and is refused
        with tempfile.TemporaryDirectory() as td:
            agent_dir = self._setup_agent_dir(td, models_json={"providers": {}})
            code, out, err, _, _ = self._run_cli(
                ["--agent-dir", str(agent_dir), "--overrides", "--json"],
                [_json_response({"data": live})],
            )
            self.assertEqual(code, 0, err)
            pid = json.loads(out)["overrides"]["plan_id"]
            (agent_dir / "models.json").write_text('{"providers": {"other": {}}}\n', encoding="utf-8")
            code, _, err, _, _ = self._run_cli(
                ["--agent-dir", str(agent_dir), "--overrides", "--write", pid],
                [_json_response({"data": live})],
            )
            self.assertEqual(code, 2)
            self.assertIn("plan changed", err)


if __name__ == "__main__":
    unittest.main()
