# Changelog

## 1.2.2 - 2027-01-01

### Fixed

- CSP X-Ray: nonce matched inline scripts are now explicitly verified; strict-dynamic keeps
  ignoring `'unsafe-inline'` for scripts when no matching nonce/hash is present; duplicate
  directives keep the first copy as browsers do; `base-hijack` stays allowed when `base-uri`
  is absent (no inheritance from `default-src`).
- New regression tests: data: script blocked by `default-src *`, nonce match/mismatch for
  inline scripts, duplicate-directive first-wins, and non-object report JSON handling.

## 1.2.1 - 2027-01-01

### Fixed

- `lab.report` and the control-deck health probe no longer follow HTTP
  redirects, so a stray local service cannot bounce an assessment
  off its chosen loopback target; a redirect response is now reported
  as unavailable/offline.
- `lab.xray --report` now rejects report files whose top-level JSON value
  is not an object (array, scalar, string) with a clean usage error
  instead of a traceback.
- The control deck now honours `--help`/`-h` and `--version`/`-V` (and
  rejects unknown arguments with exit status 2) instead of opening the
  interactive deck for every invocation.
- `--fail-on` errors in `lab.report` and `lab.xray` are flushed after the
  stdout summary, so piped output keeps the documented order.
- Markdown reports escape the observed profile and error text like every
  other cell, so a malformed local service cannot break the report layout.
- Package metadata: the PyPI `Homepage` URL now points at the GitHub
  Pages site, the deprecated table-form `license` and license classifier
  are replaced with the SPDX expression setuptools now requires, and the
  asset generator derives its version label from `lab.__version__`
  instead of a hardcoded string.

## 1.2.0 - 2026-12-20

### Added

- New offline **CSP X-Ray** in `lab/xray.py` (`python3 -m lab.xray` /
  `styx-lab-xray`): a stdlib-only CSP3 source-list matcher with directive
  fallback chains, nonce/hash and `'strict-dynamic'` handling, scheme upgrades,
  host/port/path wildcards, and browser-style `'unsafe-inline'` suppression.
- A deterministic 12-probe matrix (8 attack + 4 compatibility probes) with a
  scoped `A+`–`F` grade based on blocked attack probes, plus severity-ranked
  policy audit findings and remediation hints.
- X-Ray CLI options `--policy`, `--policy-file`, `--profile`, `--report`,
  `--origin`, `--test ACTION[:VALUE]`, `--json`, and
  `--fail-on {none,low,medium,high,critical}`.
- Assessment reports now include `xray` evidence in JSON and a "CSP X-Ray"
  section (probe table and audit findings) in Markdown. The terminal control
  deck exposes X-Ray as menu option `[7]`.
- The generated website now has an interactive CSP X-Ray section driven by
  precomputed `lab.xray.run_xray()` data, with secure/weak/baseline policy
  tabs, probe decisions, grades, and audit findings in English and Turkish.
- New `tests/test_xray.py` covering parser/matcher semantics, probes, audit
  rules, CLI gates, report integration, and malformed inputs; 98 tests total.

### Fixed

- `lab.headers` no longer flags `'unsafe-inline'`/`'unsafe-eval'` from
  `default-src` when `script-src`/`style-src` explicitly overrides it, and
  duplicate CSP directives now keep the first occurrence as browsers do.
- `lab.headers.analyze()` now returns findings in deterministic severity order.
- `lab.report.assess()` no longer crashes on unhashable JSON `profile` values
  (such as a list or object) returned by a malformed local service.
- Markdown report cells now escape backslashes, pipes, and line breaks
  consistently, including X-Ray probe and audit rows.
- `lab.tui.health()` now bounds response reads to 64 KB and rejects
  non-printable or oversized profile strings before displaying them.
- `install-to-repo.sh` now ships the missing assets, tools, website,
  `docs/index.html`, `lab/xray.py`, `tests/test_xray.py`, and the Pages
  workflow.

## 1.1.0 - 2026-11-22

### Added

- New `weak` training profile: every demonstrated header is present, but with
  deliberately unsafe values (wildcard CSP with `unsafe-inline`/`unsafe-eval`,
  `sniff`, `unsafe-url`, wildcard permissions, and an invalid
  `X-Frame-Options`).
- New pure `lab.headers` module with severity-ranked findings, explanations,
  and remediation hints for the five training headers.
- Assessment reports now include `findings` and `finding_summary`, a Markdown
  findings table, and per-profile interpretation text.
- `--fail-on {none,low,medium,high,critical}` lets automation fail on findings
  while still writing the JSON/Markdown report.
- `--timeout` for the report CLI, validated to `0 < timeout <= 30` seconds.
- Control deck entry for the weak profile and live status for port `8767`.
- Tests for header analysis, weak-profile assessment, threshold behavior,
  timeout validation, and bounded response reads.

### Fixed

- The `Server` token now derives from the release version instead of drifting
  from a hardcoded `STYX-LAB/1.0`.
- An `unknown` health profile is no longer displayed as a healthy green state
  in the control deck.
- Local assessment responses are bounded to 1 MB, so a misbehaving local
  service cannot exhaust memory.
- Assessment timeout and port validation raise clean errors instead of
  surfacing raw socket or parsing exceptions.
- Fixed terminal box alignment: layout now measures display cells, so emoji
  rows no longer push the right border one column out.
- Hardened the control-deck health probe and the assessment tool against JSON
  arrays, scalars, non-string profiles, and malformed HTTP responses instead of
  crashing on startup.
- Removed the trailing space from the `Server` response header.
- `lab.report` now reports an unwritable output directory as a clean error and
  exits with status 1 instead of printing a traceback.
- `install-to-repo.sh` ships `README_TR.md`, the logo, `FUNDING.yml`, and
  itself, and refuses to run when source and target are the same repository.

### Changed

- Package metadata now declares a build backend, console scripts, classifiers,
  keywords, and project URLs.
- CI uses `actions/checkout@v7` and `actions/setup-python@v7` to clear the
  Node.js 20 deprecation warnings.

## v1.0.1

- Added a STYHQ-branded lock-to-unlocked startup sequence before the terminal dashboard.
- Added test coverage for animated TTY and fast non-interactive startup paths.
- Clarified that the splash is visual only and does not perform authentication.
- Removed generated Python cache files from the release archive.


## v1.0.0

- Added a local-only HTTP Security Headers training service.
- Added baseline and secure profiles, health and header metadata endpoints.
- Added the STYX-LAB / STYHQ terminal control deck and local status indicators.
- Added loopback-only assessment reports in JSON and Markdown.
- Expanded test coverage and cross-version CI configuration.
- Documented scope, limitations, remediation, and responsible use.

## v0.1.0

- Initialized project structure, methodology, and scenario template.
- Added initial test workflow and contribution/security guidance.
