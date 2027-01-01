# Roadmap

This roadmap describes possible follow-up work, not currently implemented features.

## v1.0.1 baseline

- [x] Local-only HTTP security headers lab
- [x] Baseline and secure profiles
- [x] STYX-LAB / STYHQ terminal control deck with lock-opening startup animation
- [x] JSON and Markdown evidence reports
- [x] Automated tests and CI workflow

## v1.1.0 baseline

- [x] Three training profiles: baseline, secure, and weak
- [x] Severity-ranked header findings with remediation hints
- [x] `--fail-on` threshold for automation
- [x] JSON and Markdown evidence reports

## v1.2.0 baseline

- [x] Offline CSP X-Ray engine with CSP3 source matching and audit findings
- [x] 12 deterministic probes, scoped grade, and `--fail-on` CLI gate
- [x] X-Ray evidence in JSON/Markdown reports, TUI option `[7]`, and the site
- [x] Bug fixes: CSP fallback/duplicate handling, report profile safety,
      bounded health reads, and complete installer manifest

## v1.2.1 baseline

- [x] Refuse HTTP redirects in the assessment and health probe (loopback-only guarantee)
- [x] Reject non-object JSON reports in `lab.xray --report` with a clean usage error
- [x] Control-deck `--help`/`--version` instead of always opening the interactive deck

## Future candidates

- [ ] Add another self-contained web defensive scenario with dedicated tests
- [ ] Add optional report metadata supplied by the user
- [ ] Improve accessibility and terminal-width behavior
- [ ] Publish example reports produced by the test suite

Features should be added only when they have explicit acceptance criteria,
repeatable steps, a clear scope, and tests where practical.
