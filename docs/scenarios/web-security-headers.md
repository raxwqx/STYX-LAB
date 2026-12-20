# Scenario: HTTP Security Headers

## Objective

Compare baseline and secure HTTP responses, inspect browser security headers,
and generate a local evidence report.

## Scope and safety

- The training server binds only to `127.0.0.1`.
- Python standard library only; no third-party packages required.
- This is an educational HTTP service, not production software.
- The report tool only contacts IPv4 loopback at the port you specify.

## Run the baseline profile

From the repository root, run:

    python3 lab/web/security_headers_lab.py --profile baseline --port 8765

In another terminal:

    curl -i http://127.0.0.1:8765/

Expected: HTTP 200 and the five training security headers absent.

## Run the secure profile

In a separate terminal:

    python3 lab/web/security_headers_lab.py --profile secure --port 8766

Inspect the response and health endpoint:

    curl -i http://127.0.0.1:8766/
    curl -i http://127.0.0.1:8766/health
    curl -i http://127.0.0.1:8766/api/headers

The secure response should include:

| Header | Purpose |
|---|---|
| `Content-Security-Policy` | Restricts resource sources and framing. |
| `X-Content-Type-Options: nosniff` | Prevents content-type guessing. |
| `Referrer-Policy` | Controls browser referrer information. |
| `Permissions-Policy` | Restricts the listed browser features. |
| `X-Frame-Options: DENY` | Adds a framing restriction for compatible browsers. |

## Run the weak profile

In a separate terminal:

    python3 lab/web/security_headers_lab.py --profile weak --port 8767

Inspect the response:

    curl -i http://127.0.0.1:8767/

Every training header is present, but the values are deliberately unsafe:
a wildcard CSP with `unsafe-inline` and `unsafe-eval`, `sniff` instead of
`nosniff`, `unsafe-url` referrer leakage, wildcard permissions, and an invalid
`X-Frame-Options` value. This profile teaches why presence checks alone are
not enough.

## Generate evidence reports

With a profile running:

    python3 -m lab.report --port 8766

This writes `reports/latest-assessment.json` and
`reports/latest-assessment.md`. The report includes nine exact-match checks
plus severity-ranked header findings with remediation hints. The assessment
reports observed behavior; it is not a full application security audit. An
unavailable service produces an `unavailable` result and a non-zero exit code.

To fail automation when the weak profile is detected:

    python3 -m lab.report --port 8767 --fail-on medium

The report is written before the exit status is decided.

## Inspect the policy with CSP X-Ray

Each assessment embeds an offline X-Ray result for the observed CSP. Run the
X-Ray directly, with no server needed:

    python3 -m lab.xray --profile secure
    python3 -m lab.xray --profile weak --fail-on medium
    python3 -m lab.xray --policy "default-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
    python3 -m lab.xray --report reports/latest-assessment.json --json

The secure profile blocks 8/8 attack probes (grade `A+`); the weak profile
blocks 1/8 (grade `F`). The X-Ray is a deterministic teaching model of CSP3
source matching and policy shape. It does not execute JavaScript, parse HTML,
or replace testing in a real browser.

## Risk and remediation

Missing browser security headers can weaken protections depending on the
application and its other controls. Choose policies appropriate for the real
application, verify required functionality, and re-test after changes.
Headers complement secure coding and do not replace it. HSTS is not set in
this plain-HTTP loopback exercise; it is intended for properly configured
HTTPS deployments.

## Automated re-test

    python3 -m unittest discover -s tests -v

Review failures rather than assuming that a configuration is correct.

## Cleanup and limitations

Stop services with `Ctrl+C`. Do not expose the training server publicly. The
example is not a production web framework or a complete security assessment.
