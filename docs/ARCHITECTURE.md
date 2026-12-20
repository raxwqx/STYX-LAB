# Architecture

STYX-LAB is intentionally local-first and dependency-free at runtime.

## Components

- `lab/web/security_headers_lab.py` hosts an HTTP exercise on IPv4 loopback.
  Three profiles are available: `baseline` (no headers), `secure` (hardened
  values), and `weak` (all headers present with unsafe values).
- `lab/headers.py` turns observed header values into severity-ranked findings
  with remediation notes. It is a pure module and performs no requests.
- `lab/tui.py` is the interactive STYX-LAB / STYHQ terminal control deck. Its
  lock-to-unlocked splash is a visual startup sequence only, not authentication.
  It checks lab health endpoints instead of treating any open port as healthy.
- `lab/report.py` checks one explicitly selected loopback port and produces
  JSON and Markdown evidence reports. It does not resolve or contact remote hosts.
  Each assessment also embeds the `lab.xray` result for the observed CSP.
- `lab/xray.py` is the offline CSP X-Ray: a pure CSP3 source-list matcher,
  12 deterministic attack/compatibility probes, a scoped grade, and a
  policy audit. It performs no network requests and is not a browser engine.
- `tests/` validates HTTP behavior, report output, CSP matching, UI startup,
  and source layout.
- `tools/make_site.py` builds `docs/index.html`, the interactive pipeline and
  X-Ray page. The page pulls each stage from the modules with `inspect` and
  precomputes X-Ray profiles with `lab.xray.run_xray()`; the `site` job in CI
  rebuilds it and fails if the committed page is stale.
- `.github/workflows/tests.yml` runs regression tests on supported Python versions.
- `.github/workflows/pages.yml` publishes `docs/` to GitHub Pages.

## Boundaries

The server binds to `127.0.0.1` only. The assessment module hard-codes the same
loopback host. The report is evidence about the specific training endpoint,
not a guarantee that a complete application is secure.

## Live map

The same five stages are clickable at <https://raxwqx.github.io/STYX-LAB/>.
Selecting a stage shows its source and the command that runs it.

## Data flow

1. A user starts a local lab profile from the terminal menu or CLI.
2. The user observes HTTP responses manually or through the report module.
3. A report records observed headers, health metadata, check results, graded
   findings, timestamp, target port, and summary.
4. Automated tests validate baseline, secure, and weak profile behavior.
5. For each observed policy, `lab.xray` evaluates concrete probes and audits
   the CSP; the report stores that evidence and the website renders precomputed
   results without reimplementing the matcher in JavaScript.

## CSP X-Ray boundaries

The X-Ray models source-list matching (`'self'`, schemes, hosts, ports, paths,
nonces, hashes, `'strict-dynamic'`) and directive fallback chains closely enough
to teach and review policies. It does not execute scripts, parse HTML, detect
script gadgets, or test real browser quirks. Its grade describes only the
built-in attack probes against the lab origin.
