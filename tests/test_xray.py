import contextlib
import io
import json
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from lab.headers import SEVERITY_RANK
from lab.report import assess, to_markdown
from lab.web.security_headers_lab import (
    PROFILE_HEADERS,
    SECURITY_HEADERS,
    WEAK_HEADERS,
    create_server,
)
from lab.xray import (
    DEFAULT_ORIGIN,
    PROBES,
    check,
    format_result,
    main as xray_main,
    normalize_origin,
    parse_policy,
    run_xray,
)

ROOT = Path(__file__).resolve().parents[1]


def run_cli(argv):
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        try:
            code = xray_main(argv)
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
    return code, stdout.getvalue(), stderr.getvalue()


@contextlib.contextmanager
def running_server(profile):
    server = create_server(profile, 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def _unused_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class PolicyParsingTests(unittest.TestCase):
    def test_parse_policy_normalizes_directive_names(self):
        parsed = parse_policy("  Default-Src 'self'; SCRIPT-SRC 'nonce-AbC'  https://cdn.example  ")
        self.assertEqual(parsed["default-src"], ["'self'"])
        self.assertEqual(parsed["script-src"], ["'nonce-AbC'", "https://cdn.example"])

    def test_parse_policy_keeps_first_duplicate_directive(self):
        parsed = parse_policy("script-src https://first.example; script-src *")
        self.assertEqual(parsed["script-src"], ["https://first.example"])

    def test_parse_policy_handles_empty_and_none(self):
        self.assertEqual(parse_policy(None), {})
        self.assertEqual(parse_policy(""), {})
        self.assertEqual(parse_policy(" ; ; "), {})

    def test_parse_policy_rejects_non_text(self):
        for policy in (7, [], {}):
            with self.subTest(policy=policy), self.assertRaises(ValueError):
                parse_policy(policy)

    def test_normalize_origin_validates_and_canonicalizes(self):
        self.assertEqual(normalize_origin("HTTP://127.0.0.1:80/"), "http://127.0.0.1")
        self.assertEqual(normalize_origin("https://Example.COM:443/path"), "https://example.com")
        self.assertEqual(normalize_origin("http://127.0.0.1:8766"), DEFAULT_ORIGIN)
        for origin in ("", "127.0.0.1:8766", "ftp://example.com", "http://", "http://host:99999"):
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                normalize_origin(origin)


class RequestEvaluationTests(unittest.TestCase):
    def test_same_origin_self_matches_scheme_host_and_port(self):
        policy = "default-src 'self'"
        allowed = check(policy, "script", "/app.js")
        self.assertTrue(allowed["allowed"])
        self.assertEqual(allowed["source"], "'self'")
        self.assertEqual(allowed["directive"], "default-src")

        denied = check(policy, "script", "http://127.0.0.1:9999/app.js")
        self.assertFalse(denied["allowed"])
        self.assertEqual(denied["reason"], "blocked-by-source-list")

        explicit_port = check(
            policy, "script", "http://127.0.0.1:80/app.js", origin="http://127.0.0.1"
        )
        self.assertTrue(explicit_port["allowed"])

    def test_wildcard_matches_network_schemes_but_not_data_or_blob(self):
        policy = "default-src *"
        for url in ("https://evil.example/x", "http://evil.example/x", "wss://evil.example/socket"):
            with self.subTest(url=url):
                self.assertTrue(check(policy, "connect", url)["allowed"])
        for url in ("data:text/javascript,alert(1)", "blob:https://evil.example/abc"):
            with self.subTest(url=url):
                result = check(policy, "script", url)
                self.assertFalse(result["allowed"])
                self.assertEqual(result["reason"], "blocked-by-source-list")

    def test_explicit_data_scheme_allows_data_urls(self):
        policy = "img-src 'self' data:"
        result = check(policy, "img", "data:image/png;base64,AAAA")
        self.assertTrue(result["allowed"])
        self.assertEqual(result["source"], "data:")

    def test_scheme_source_matching_allows_http_to_https_upgrade(self):
        self.assertTrue(check("img-src https:", "img", "https://a.example/x")["allowed"])
        self.assertFalse(check("img-src https:", "img", "http://a.example/x")["allowed"])
        self.assertTrue(check("img-src http:", "img", "http://a.example/x")["allowed"])
        self.assertTrue(check("img-src http:", "img", "https://a.example/x")["allowed"])

    def test_host_source_wildcards_ports_and_paths(self):
        wildcard_policy = "img-src *.example.com"
        wildcard_sub = check(wildcard_policy, "img", "https://a.example.com/x.png")
        self.assertTrue(wildcard_sub["allowed"])
        self.assertEqual(wildcard_sub["source"], "*.example.com")
        self.assertTrue(check(wildcard_policy, "img", "https://deep.a.example.com/x.png")["allowed"])
        self.assertFalse(check(wildcard_policy, "img", "https://example.com/x.png")["allowed"])
        self.assertFalse(check(wildcard_policy, "img", "https://evilexample.com/x.png")["allowed"])

        path_policy = "img-src https://cdn.example.com/lib/ https://exact.example.com/p.png"
        prefix = check(path_policy, "img", "https://cdn.example.com/lib/icon.png")
        self.assertTrue(prefix["allowed"])
        self.assertEqual(prefix["source"], "https://cdn.example.com/lib/")
        self.assertFalse(check(path_policy, "img", "https://cdn.example.com/other/icon.png")["allowed"])

        exact = check(path_policy, "img", "https://exact.example.com/p.png?cache=1")
        self.assertTrue(exact["allowed"])
        self.assertFalse(check(path_policy, "img", "https://exact.example.com/p.png/extra")["allowed"])

        port_policy = "img-src https://images.example:8443"
        self.assertTrue(check(port_policy, "img", "https://images.example:8443/a.png")["allowed"])
        self.assertFalse(check(port_policy, "img", "https://images.example/a.png")["allowed"])

        wildcard_port = "img-src https://images.example:*"
        self.assertTrue(check(wildcard_port, "img", "https://images.example:9000/a.png")["allowed"])

    def test_host_source_without_scheme_uses_origin_scheme_with_upgrade(self):
        policy = "img-src images.example"
        self.assertTrue(check(policy, "img", "https://images.example/a.png")["allowed"])
        self.assertTrue(check(policy, "img", "http://images.example/a.png")["allowed"])
        self.assertFalse(check(policy, "img", "http://images.example:8080/a.png")["allowed"])

    def test_directive_fallback_chains_and_overrides(self):
        self.assertTrue(check("default-src 'none'; object-src 'self'", "object", "/x.swf")["allowed"])
        self.assertFalse(check("default-src 'self'; object-src 'none'", "object", "/x.swf")["allowed"])

        worker_from_script = check("script-src 'self'", "worker", "/worker.js")
        self.assertTrue(worker_from_script["allowed"])
        self.assertEqual(worker_from_script["directive"], "script-src")

        worker_from_child = check("child-src https://worker.example", "worker", "https://worker.example/w.js")
        self.assertTrue(worker_from_child["allowed"])
        self.assertEqual(worker_from_child["directive"], "child-src")

        worker_override = check(
            "worker-src 'none'; child-src https://worker.example; script-src 'self'",
            "worker",
            "https://worker.example/w.js",
        )
        self.assertFalse(worker_override["allowed"])
        self.assertEqual(worker_override["directive"], "worker-src")

        frame_from_child = check("child-src https://frames.example", "frame", "https://frames.example/x")
        self.assertTrue(frame_from_child["allowed"])
        self.assertEqual(frame_from_child["directive"], "child-src")

    def test_script_src_elem_does_not_govern_eval(self):
        policy = "default-src 'none'; script-src 'unsafe-eval'; script-src-elem 'self'"
        self.assertTrue(check(policy, "script", "/app.js")["allowed"])
        self.assertEqual(check(policy, "script", "/app.js")["directive"], "script-src-elem")
        self.assertFalse(check(policy, "script", "https://evil.example/x.js")["allowed"])
        self.assertTrue(check(policy, "script-eval")["allowed"])
        self.assertEqual(check(policy, "script-eval")["directive"], "script-src")
        self.assertFalse(check(policy, "script-inline")["allowed"])

    def test_base_form_and_frame_ancestors_do_not_fall_back_to_default_src(self):
        base = check("default-src 'none'", "base", "https://evil.example/")
        self.assertTrue(base["allowed"])
        self.assertEqual(base["reason"], "unrestricted")
        self.assertIsNone(base["directive"])

        form = check("default-src 'none'", "form", "https://evil.example/")
        self.assertTrue(form["allowed"])
        self.assertIsNone(form["directive"])

        frame_ancestors = check("default-src 'none'", "frame-ancestors", "https://evil.example/")
        self.assertTrue(frame_ancestors["allowed"])
        self.assertIsNone(frame_ancestors["directive"])

        constrained = check("frame-ancestors 'none'; base-uri 'self'; form-action 'self'", "base", "https://evil.example/")
        self.assertFalse(constrained["allowed"])
        self.assertEqual(constrained["directive"], "base-uri")

    def test_nonce_permits_inline_and_external_scripts(self):
        policy = "script-src 'nonce-AbCd1234'"
        inline = check(policy, "script-inline", nonce="AbCd1234")
        self.assertTrue(inline["allowed"])
        self.assertEqual(inline["reason"], "nonce")
        external = check(policy, "script", "https://cdn.example/app.js", nonce="AbCd1234")
        self.assertTrue(external["allowed"])
        self.assertEqual(external["source"], "'nonce-AbCd1234'")
        wrong = check(policy, "script-inline", nonce="wrong")
        self.assertFalse(wrong["allowed"])
        self.assertEqual(wrong["reason"], "blocked-by-source-list")

    def test_unsafe_inline_is_ignored_when_nonce_hash_or_strict_dynamic_present(self):
        nonce_policy = "script-src 'unsafe-inline' 'nonce-AbCd'"
        blocked = check(nonce_policy, "script-inline")
        self.assertFalse(blocked["allowed"])
        self.assertEqual(blocked["reason"], "unsafe-inline-ignored")
        self.assertIn("'unsafe-inline'", blocked["ignored"])

        hash_policy = "style-src 'unsafe-inline' 'sha256-AbCd='"
        blocked_style = check(hash_policy, "style-inline")
        self.assertFalse(blocked_style["allowed"])
        self.assertEqual(blocked_style["reason"], "unsafe-inline-ignored")

        strict_policy = "script-src 'unsafe-inline' 'strict-dynamic' 'nonce-AbCd'"
        blocked_strict = check(strict_policy, "script-inline")
        self.assertFalse(blocked_strict["allowed"])
        self.assertEqual(blocked_strict["reason"], "unsafe-inline-ignored")

        plain_policy = "script-src 'unsafe-inline'"
        allowed = check(plain_policy, "script-inline")
        self.assertTrue(allowed["allowed"])
        self.assertEqual(allowed["reason"], "unsafe-inline")

    def test_hash_matching_handles_quotes_and_algorithm_case(self):
        policy = "script-src 'sha256-AbCd='"
        self.assertTrue(check(policy, "script-inline", hash_value="'SHA256-AbCd='")["allowed"])
        self.assertEqual(check(policy, "script-inline", hash_value="sha256-AbCd=")["reason"], "hash")
        self.assertFalse(check(policy, "script-inline", hash_value="sha256-other=")["allowed"])

    def test_strict_dynamic_ignores_host_sources_for_parser_inserted_scripts(self):
        policy = "script-src 'nonce-AbCd' 'strict-dynamic' https://cdn.example"
        parser_inserted = check(policy, "script", "https://cdn.example/app.js")
        self.assertFalse(parser_inserted["allowed"])
        self.assertEqual(parser_inserted["reason"], "strict-dynamic")

        trusted = check(policy, "script", "https://cdn.example/app.js", trusted=True)
        self.assertTrue(trusted["allowed"])
        self.assertEqual(trusted["reason"], "strict-dynamic")

        with_nonce = check(policy, "script", "https://anywhere.example/app.js", nonce="AbCd")
        self.assertTrue(with_nonce["allowed"])
        self.assertEqual(with_nonce["reason"], "nonce")

    def test_eval_requires_unsafe_eval(self):
        self.assertTrue(check("script-src 'unsafe-eval'", "script-eval")["allowed"])
        self.assertFalse(check("script-src 'nonce-AbCd' 'strict-dynamic'", "script-eval")["allowed"])
        self.assertTrue(check("default-src 'unsafe-eval'", "script-eval")["allowed"])

    def test_empty_source_list_blocks_requests(self):
        result = check("script-src", "script", "https://cdn.example/app.js")
        self.assertFalse(result["allowed"])
        self.assertEqual(result["reason"], "empty-source-list")

    def test_unknown_action_and_invalid_urls_are_rejected(self):
        with self.assertRaises(ValueError):
            check("default-src 'self'", "teleport")
        with self.assertRaises(ValueError):
            check("default-src 'self'", "script")
        with self.assertRaises(ValueError):
            check("default-src 'self'", "script", "http://[broken")


class PolicyAuditTests(unittest.TestCase):
    def test_baseline_without_policy_gets_single_high_finding(self):
        result = run_xray(None)
        self.assertEqual(result["summary"]["total"], len(PROBES))
        self.assertEqual(result["summary"]["attack_blocked"], 0)
        self.assertEqual(result["summary"]["grade"], "F")
        self.assertEqual([finding["id"] for finding in result["findings"]], ["xray-no-policy"])

    def test_secure_profile_blocks_every_attack_probe_with_no_audit_findings(self):
        result = run_xray(SECURITY_HEADERS["Content-Security-Policy"])
        self.assertEqual(result["summary"]["attack_total"], 8)
        self.assertEqual(result["summary"]["attack_blocked"], 8)
        self.assertEqual(result["summary"]["grade"], "A+")
        self.assertEqual(result["summary"]["compat_allowed"], 2)
        self.assertEqual(result["summary"]["compat_blocked"], 2)
        self.assertEqual(result["findings"], [])
        by_id = {probe["id"]: probe for probe in result["probes"]}
        self.assertEqual(by_id["base-hijack"]["directive"], "base-uri")
        self.assertEqual(by_id["self-script"]["source"], "'self'")

    def test_weak_profile_decision_matrix_and_findings(self):
        result = run_xray(WEAK_HEADERS["Content-Security-Policy"])
        self.assertEqual(result["summary"]["attack_blocked"], 1)
        self.assertEqual(result["summary"]["grade"], "F")
        by_id = {probe["id"]: probe for probe in result["probes"]}
        self.assertTrue(by_id["inline-script"]["allowed"])
        self.assertEqual(by_id["inline-script"]["source"], "'unsafe-inline'")
        self.assertTrue(by_id["remote-script"]["allowed"])
        self.assertEqual(by_id["remote-script"]["source"], "*")
        # * does not match data: URLs.
        self.assertFalse(by_id["data-script"]["allowed"])
        self.assertFalse(by_id["data-image"]["allowed"])
        # base-uri has no default-src fallback.
        self.assertTrue(by_id["base-hijack"]["allowed"])
        self.assertIsNone(by_id["base-hijack"]["directive"])

        identifiers = {finding["id"] for finding in result["findings"]}
        self.assertIn("xray-wildcard", identifiers)
        self.assertIn("xray-unsafe-inline", identifiers)
        self.assertIn("xray-unsafe-eval", identifiers)
        self.assertIn("xray-base-uri-missing", identifiers)
        self.assertIn("xray-frame-ancestors-missing", identifiers)
        self.assertEqual(result["finding_summary"]["total"], len(result["findings"]))
        ranks = [SEVERITY_RANK[finding["severity"]] for finding in result["findings"]]
        self.assertEqual(ranks, sorted(ranks))

    def test_audit_detects_short_and_invalid_nonces(self):
        short = run_xray(
            "default-src 'self'; script-src 'nonce-abc' 'strict-dynamic' "
            "https://cdn.example 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'"
        )
        identifiers = {finding["id"] for finding in short["findings"]}
        self.assertIn("xray-short-nonce", identifiers)
        self.assertIn("xray-unsafe-inline-ignored", identifiers)
        self.assertIn("xray-strict-dynamic-ignores-sources", identifiers)

        invalid = run_xray(
            "default-src 'self'; script-src 'nonce-***'; base-uri 'none'; frame-ancestors 'none'"
        )
        self.assertIn("xray-invalid-nonce", {finding["id"] for finding in invalid["findings"]})

    def test_audit_detects_duplicate_and_combined_none_and_insecure_sources(self):
        duplicate = run_xray(
            "default-src 'self'; default-src *; base-uri 'self'; frame-ancestors 'none'"
        )
        duplicate_ids = {finding["id"] for finding in duplicate["findings"]}
        self.assertIn("xray-duplicate-directive", duplicate_ids)
        self.assertNotIn("xray-wildcard", duplicate_ids)

        combined = run_xray(
            "default-src 'none' https://a.example; base-uri 'none'; frame-ancestors 'none'"
        )
        self.assertIn("xray-none-combined", {finding["id"] for finding in combined["findings"]})
        self.assertTrue(
            check("default-src 'none' https://a.example", "script", "https://a.example/x.js")["allowed"]
        )

        insecure = run_xray(
            "default-src http://example.test; base-uri 'none'; frame-ancestors 'none'"
        )
        self.assertIn("xray-insecure-source", {finding["id"] for finding in insecure["findings"]})

    def test_audit_detects_data_scripts_missing_default_and_empty_directive(self):
        data_script = run_xray(
            "default-src 'self'; script-src 'self' data: blob:; base-uri 'none'; frame-ancestors 'none'"
        )
        data_ids = {finding["id"] for finding in data_script["findings"]}
        self.assertIn("xray-data-script", data_ids)
        self.assertIn("xray-blob-script", data_ids)

        missing_default = run_xray(
            "script-src 'self'; base-uri 'none'; frame-ancestors 'none'"
        )
        self.assertIn(
            "xray-no-default-src", {finding["id"] for finding in missing_default["findings"]}
        )

        empty = run_xray(
            "default-src 'self'; script-src; base-uri 'none'; frame-ancestors 'none'"
        )
        self.assertIn("xray-empty-directive", {finding["id"] for finding in empty["findings"]})

    def test_run_xray_accepts_custom_probe_sets_and_validates_inputs(self):
        result = run_xray(
            "default-src 'self'",
            probes=[{
                "id": "one", "category": "attack", "action": "script",
                "value": "https://evil.example/x.js", "title": "One", "request": "x",
            }],
        )
        self.assertEqual(result["summary"]["total"], 1)
        self.assertEqual(result["summary"]["attack_blocked"], 1)
        self.assertEqual(result["summary"]["grade"], "A+")
        with self.assertRaises(ValueError):
            run_xray(123)
        with self.assertRaises(ValueError):
            run_xray("default-src 'self'", origin="ftp://example.com")

    def test_format_result_is_readable_and_lists_findings(self):
        text = format_result(run_xray(SECURITY_HEADERS["Content-Security-Policy"]))
        self.assertIn("CSP X-RAY", text)
        self.assertIn("ATTACK PROBES", text)
        self.assertIn("COMPATIBILITY PROBES", text)
        self.assertIn("[BLOCK] inline-script", text)
        self.assertIn("[ALLOW] self-script", text)
        self.assertIn("Attack probes blocked: 8/8 (grade A+)", text)
        self.assertIn("Policy audit findings: 0", text)

        weak_text = format_result(run_xray(WEAK_HEADERS["Content-Security-Policy"]))
        self.assertIn("[ALLOW] inline-script", weak_text)
        self.assertIn("[HIGH] xray-wildcard", weak_text)


class XrayCliTests(unittest.TestCase):
    def test_profile_secure_exits_zero_and_prints_grade(self):
        code, out, err = run_cli(["--profile", "secure"])
        self.assertEqual(code, 0, err)
        self.assertIn("Attack probes blocked: 8/8 (grade A+)", out)

    def test_profile_weak_json_returns_structured_result(self):
        code, out, err = run_cli(["--profile", "weak", "--json"])
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(payload["summary"]["grade"], "F")
        self.assertEqual(payload["policy"], WEAK_HEADERS["Content-Security-Policy"])
        self.assertEqual(payload["origin"], DEFAULT_ORIGIN)

    def test_fail_on_gate_works_for_weak_and_secure(self):
        code, out, err = run_cli(["--profile", "weak", "--fail-on", "medium"])
        self.assertEqual(code, 1)
        self.assertIn("fail-on", err.lower())
        self.assertIn("Attack probes blocked: 1/8", out)

        code, _out, err = run_cli(["--profile", "secure", "--fail-on", "low"])
        self.assertEqual(code, 0, err)

    def test_custom_probe_and_policy_options(self):
        code, out, err = run_cli([
            "--policy", "default-src 'self'",
            "--test", "script:https://evil.example/x.js",
        ])
        self.assertEqual(code, 0, err)
        self.assertIn("CUSTOM PROBES", out)
        self.assertIn("[BLOCK] custom-1", out)

        code, out, err = run_cli([
            "--policy", "default-src 'unsafe-inline'",
            "--test", "script-inline",
            "--json",
        ])
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(len(payload["probes"]), 1)
        self.assertEqual(payload["probes"][0]["category"], "custom")
        self.assertTrue(payload["probes"][0]["allowed"])
        self.assertEqual(payload["summary"]["grade"], "n/a")

    def test_policy_file_and_report_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            policy_path = Path(directory) / "policy.txt"
            policy_path.write_text("default-src 'none'\n", encoding="utf-8")
            code, out, err = run_cli(["--policy-file", str(policy_path), "--json"])
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(out)["policy"], "default-src 'none'")

            report_path = Path(directory) / "report.json"
            report_path.write_text(
                json.dumps({
                    "profile": "weak",
                    "xray": {"policy": "default-src 'none'"},
                }),
                encoding="utf-8",
            )
            code, out, err = run_cli(["--report", str(report_path), "--json"])
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(out)["policy"], "default-src 'none'")

            legacy_path = Path(directory) / "legacy.json"
            legacy_path.write_text(json.dumps({"profile": "secure"}), encoding="utf-8")
            code, out, err = run_cli(["--report", str(legacy_path), "--json"])
            self.assertEqual(code, 0, err)
            self.assertEqual(
                json.loads(out)["policy"], SECURITY_HEADERS["Content-Security-Policy"]
            )

    def test_invalid_cli_inputs_fail_with_usage(self):
        cases = [
            ["--policy", "default-src 'self'", "--test", "bogus"],
            ["--policy", "default-src 'self'", "--test", "script"],
            ["--policy", "default-src 'self'", "--origin", "ftp://example.com"],
            ["--profile", "nope"],
            ["--policy", "default-src 'self'", "--profile", "secure"],
        ]
        for argv in cases:
            with self.subTest(argv=argv):
                code, _out, err = run_cli(argv)
                self.assertEqual(code, 2)
                self.assertIn("usage:", err)

    def test_report_with_non_object_json_fails_with_usage(self):
        with tempfile.TemporaryDirectory() as directory:
            for payload in ("[]", "42", '"text"'):
                with self.subTest(payload=payload):
                    report_path = Path(directory) / "report.json"
                    report_path.write_text(payload, encoding="utf-8")
                    code, _out, err = run_cli(["--report", str(report_path)])
                    self.assertEqual(code, 2)
                    self.assertIn("JSON object", err)
                    self.assertNotIn("Traceback", err)


class XrayIntegrationTests(unittest.TestCase):
    def test_report_includes_xray_evidence_and_markdown_section(self):
        with running_server("secure") as port:
            secure = assess(port, timeout=2)
        self.assertEqual(secure["xray"]["summary"]["grade"], "A+")
        self.assertEqual(secure["xray"]["findings"], [])
        secure_md = to_markdown(secure)
        self.assertIn("## CSP X-Ray", secure_md)
        self.assertIn("Attack probes blocked:** 8/8", secure_md)
        self.assertNotIn("### CSP X-Ray Policy Audit", secure_md)

        with running_server("weak") as port:
            weak = assess(port, timeout=2)
        self.assertEqual(weak["xray"]["summary"]["grade"], "F")
        weak_md = to_markdown(weak)
        self.assertIn("### CSP X-Ray Policy Audit", weak_md)
        self.assertIn("xray-wildcard", weak_md)
        json.dumps(weak)

        with running_server("baseline") as port:
            baseline = assess(port, timeout=2)
        self.assertEqual(baseline["xray"]["policy"], None)
        self.assertEqual(baseline["xray"]["summary"]["grade"], "F")
        self.assertIn("xray-no-policy", to_markdown(baseline))

    def test_data_script_is_blocked_by_default_src_star(self):
        result = run_xray("default-src * 'unsafe-inline' 'unsafe-eval'; object-src *")
        data_script = next(p for p in result["probes"] if p["id"] == "data-script")
        self.assertFalse(data_script["allowed"])
        self.assertEqual(data_script["verdict"], "BLOCK")

    def test_strict_dynamic_ignores_unsafe_inline_for_inline_script(self):
        result = run_xray("script-src 'strict-dynamic' 'unsafe-inline'")
        inline = next(p for p in result["probes"] if p["id"] == "inline-script")
        self.assertFalse(inline["allowed"])
        self.assertEqual(inline["verdict"], "BLOCK")
        self.assertEqual(inline["reason"], "unsafe-inline-ignored")

    def test_base_uri_does_not_inherit_from_default_src(self):
        result = run_xray("default-src 'self'")
        base = next(p for p in result["probes"] if p["id"] == "base-hijack")
        self.assertTrue(base["allowed"])
        self.assertEqual(base["verdict"], "ALLOW")

    def test_duplicate_directive_keeps_first_copy(self):
        result = run_xray("script-src 'self' https://first.example; script-src *")
        remote = check(
            "script-src 'self' https://first.example; script-src *",
            "script",
            "https://evil.example/x.js",
        )
        self.assertFalse(remote["allowed"])

    def test_script_inline_with_matching_nonce_is_allowed(self):
        decision = check(
            "script-src 'nonce-abc123'",
            "script-inline",
            None,
            nonce="abc123",
        )
        self.assertTrue(decision["allowed"])
        self.assertEqual(decision["reason"], "nonce")

    def test_script_inline_without_matching_nonce_is_blocked(self):
        decision = check(
            "script-src 'nonce-abc123'",
            "script-inline",
            None,
            nonce="other",
        )
        self.assertFalse(decision["allowed"])
        self.assertEqual(decision["reason"], "blocked-by-source-list")

    def test_report_marks_unknown_profile_with_unhashable_json_safely(self):
        responses = [
            (200, {"profile": {"nested": True}, "headers": {}}, {}),
            (200, {"status": "ok", "profile": {"nested": True}}, {}),
        ]
        with patch("lab.report._get_json", side_effect=responses):
            report = assess(8766)
        self.assertEqual(report["status"], "fail")
        self.assertEqual(report["xray"]["policy"], None)
        self.assertIn("## CSP X-Ray", to_markdown(report))


if __name__ == "__main__":
    unittest.main()
