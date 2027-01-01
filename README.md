<div align="center">
  <img src="assets/hero.svg" alt="STYX-LAB — local-first HTTP security headers laboratory" width="100%">
</div>

<div align="center">

**English** &nbsp;·&nbsp; [Türkçe](README_TR.md)

[![tests](https://img.shields.io/github/actions/workflow/status/raxwqx/STYX-LAB/tests.yml?branch=main&style=flat-square&label=tests&labelColor=14243A&color=1F3A5F&logo=githubactions&logoColor=F2E8D5)](https://github.com/raxwqx/STYX-LAB/actions/workflows/tests.yml)
[![ci](https://img.shields.io/github/actions/workflow/status/raxwqx/STYX-LAB/tests.yml?branch=main&style=flat-square&label=ci&labelColor=14243A&logo=githubactions&logoColor=F2E8D5)](https://github.com/raxwqx/STYX-LAB/actions/workflows/tests.yml)
[![release](https://img.shields.io/github/v/release/raxwqx/STYX-LAB?style=flat-square&labelColor=14243A&color=F2E8D5&logo=github&logoColor=14243A)](https://github.com/raxwqx/STYX-LAB/releases)
[![python](https://img.shields.io/badge/python-3.11%2B-F2E8D5?style=flat-square&labelColor=14243A&logo=python&logoColor=14243A)](pyproject.toml)
[![license](https://img.shields.io/badge/license-MIT-F2E8D5?style=flat-square&labelColor=14243A&logo=opensourceinitiative&logoColor=14243A)](LICENSE)

</div>

---

> A security headers lab you can read in one afternoon.
>
> ◆ &nbsp;No containers. Five Python modules and the standard library.
> ◆ &nbsp;No external targets. Every request goes to `127.0.0.1`.
> ◆ &nbsp;No hidden checks. Nine checks, eight findings, every value written down.
> ◆ &nbsp;No network needed. The offline CSP X-Ray grades 12 probes and audits your policy.

<div align="center">
  <img src="assets/demo.gif" alt="A real terminal run: the weak profile is served, its headers are inspected, and the graded report trips the medium threshold" width="880">
</div>

<div align="center"><sub>The GIF is not a mock-up. It is rendered from the CLI's own output by <code>tools/make_assets.py</code>.</sub></div>

---

## What it is

STYX-LAB is a from-scratch HTTP security headers laboratory. It serves the same
page under three profiles, walks the response header by header, grades every
value it sees, simulates Content-Security-Policy decisions with an offline
CSP X-Ray, and writes the evidence to JSON and Markdown.

The point is not to compete with a production scanner. The point is that the
entire loop — profile, server, checks, grading, X-Ray, report — fits in five
modules, and you can audit all of it.

<div align="center">
  <a href="https://raxwqx.github.io/STYX-LAB/">
    <img src="assets/pipeline.svg" alt="Assessment pipeline: profile, local server, header inspection, nine checks with grading, JSON and Markdown reports" width="100%">
  </a>
</div>

<div align="center"><sub>The stages run in order, locally. The note at the bottom is the part that makes the output safe to publish.</sub></div>

<div align="center"><sub><a href="https://raxwqx.github.io/STYX-LAB/">open the live pipeline</a> &#183; click a stage to read its code and the command that runs it</sub></div>

<div align="center"><sub><a href="docs/ARCHITECTURE.md">read the architecture notes</a> &#183; every stage is one module</sub></div>

<div align="center">
  <img src="assets/divider.svg" alt="" width="100%">
</div>

## Install

STYX-LAB is a pure-Python package; there is nothing to compile and no runtime
dependencies. Python 3.11 or newer. The server uses only the standard library,
and CI runs on Linux with Python 3.11, 3.12, and 3.13.

**From source** (editable, includes the test suite):

```console
$ git clone https://github.com/raxwqx/STYX-LAB
$ cd STYX-LAB
$ python3 -m venv .venv && . .venv/bin/activate
$ pip install -e .
$ styx-lab
```

`styx-lab` opens the terminal control deck. Inside a checkout without
installing, `python3 lab/tui.py` does the same thing. The lab itself needs no
install at all: `python3 lab/web/security_headers_lab.py` runs from the clone.

---

## Quickstart

```console
$ python3 lab/web/security_headers_lab.py --profile secure --port 8766
STYX-LAB 1.2.2 | profile=secure
STYHQ local node: http://127.0.0.1:8766/
Press Ctrl+C to stop.
```

In a second terminal, read the headers the server actually sends:

```console
$ curl -sI 127.0.0.1:8766 | grep -E 'HTTP|Server|Content-Security|X-Frame|Referrer'
HTTP/1.0 200 OK
Server: STYX-LAB/1.2.2
Content-Security-Policy: default-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'
Referrer-Policy: strict-origin-when-cross-origin
X-Frame-Options: DENY
```

Then assess the running profile:

```console
$ python3 -m lab.report --port 8766
Assessment result: PASS
Header findings: 0
Fail-on: none
JSON report: reports/latest-assessment.json
Markdown report: reports/latest-assessment.md
```

Redirects are refused: a stray local service cannot bounce the assessment
(or the control deck's health probe) to a different target.

The interesting run is the weak profile. Every header is present, so a
presence-only check looks clean:

```console
$ python3 lab/web/security_headers_lab.py --profile weak --port 8767
STYX-LAB 1.2.2 | profile=weak
STYHQ local node: http://127.0.0.1:8767/
Press Ctrl+C to stop.
```

```console
$ python3 -m lab.report --port 8767 --fail-on medium
error: --fail-on medium: findings at or above 'medium' severity were detected
Assessment result: PASS
Header findings: 8
Fail-on: medium
JSON report: reports/latest-assessment.json
Markdown report: reports/latest-assessment.md
$ echo $?
1
```

The report is still written when the gate trips, so the evidence survives the
failed run.

---

## CSP X-Ray (new in 1.2.0)

The X-Ray answers the browser's question for a concrete request: would the
policy allow or block it, which directive governs it, and why? It is a pure,
offline CSP3 decision and audit engine in [`lab/xray.py`](lab/xray.py). It
makes no network requests and uses only the standard library.

```console
$ python3 -m lab.xray --profile weak --fail-on medium
STYX-LAB 1.2.2 // CSP X-RAY
Policy: default-src * 'unsafe-inline' 'unsafe-eval'; object-src *
...
Attack probes blocked: 1/8 (grade F)
Policy audit findings: 5
...
error: --fail-on medium: policy findings at or above 'medium' severity were detected
$ echo $?
1
```

Try your own policy or ask a single question:

```console
$ python3 -m lab.xray --policy "default-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
$ python3 -m lab.xray --profile secure --test script:https://evil.example/x.js
$ python3 -m lab.xray --report reports/latest-assessment.json --json
```

What it does:

- **Browser-style matching.** `'self'`, `*`, scheme sources (`https:`, `data:`),
  host wildcards (`*.example.com`), ports, paths, `'none'`, `'unsafe-inline'`,
  `'unsafe-eval'`, nonces, hashes, and `'strict-dynamic'` are evaluated with
  CSP3 semantics such as scheme upgrades and `'unsafe-inline'` being ignored
  when a nonce, hash, or `'strict-dynamic'` is present.
- **Directive fallback chains.** Requests resolve through their real fallback
  order; `base-uri`, `form-action`, and `frame-ancestors` do not inherit from
  `default-src`. Duplicate directives keep the first occurrence, as browsers do.
- **Deterministic probes.** Eight attack probes (inline script, eval, remote
  script, `data:` script, inline style, exfiltration fetch, evil iframe, and
  `<base>` hijack) plus four compatibility probes. The grade (`A+` to `F`) is
  based only on how many attack probes are blocked.
- **Policy audit.** Severity-ranked findings for wildcard sources, missing
  `default-src`/`base-uri`/`frame-ancestors`, `'unsafe-inline'`/`'unsafe-eval'`,
  short or invalid nonces, `data:`/`blob:` scripts, plain HTTP sources, combined
  `'none'`, stale sources under `'strict-dynamic'`, duplicate and empty
  directives.
- **Everywhere in the lab.** `lab.report` includes the full X-Ray result as
  `report["xray"]` and adds a "CSP X-Ray" section with probes and audit findings
  to the Markdown report. The terminal control deck exposes it as option `[7]`,
  and the GitHub Pages site has an interactive section fed by precomputed
  X-Ray data.

Options: `--policy`, `--policy-file`, `--profile {baseline,secure,weak}`,
`--report FILE`, `--origin URL`, `--test ACTION[:VALUE]`, `--json`, and
`--fail-on {none,low,medium,high,critical}`. Installed packages also expose the
`styx-lab-xray` console script.

Scope: the X-Ray is a teaching and review model, not a browser engine. It does
not execute JavaScript, parse HTML, detect script gadgets, or replace testing
in real browsers, and its grade is not a universal policy rating.

---

## The five headers

| Header | `secure` value | `weak` value |
|:--|:--|:--|
| `Content-Security-Policy` | `default-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'` | `default-src * 'unsafe-inline' 'unsafe-eval'; object-src *` |
| `X-Content-Type-Options` | `nosniff` | `sniff` |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | `unsafe-url` |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=()` | `camera=*, microphone=*, geolocation=*` |
| `X-Frame-Options` | `DENY` | `ALLOWALL` |

The `baseline` profile omits all five. All three profiles send
`Cache-Control: no-store`. The weak values are teaching material: they are
never a deployment template.

The full profile table lives in
[`lab/web/security_headers_lab.py`](lab/web/security_headers_lab.py), and the
grading rules live in [`lab/headers.py`](lab/headers.py).

---

## Graded findings

Presence is not quality. The exact-match checks ask whether the lab behaved as
declared; the grader asks whether the declared values are safe. A real run
against the `weak` profile produces:

| Severity | Header | Finding |
|:--|:--|:--|
| **HIGH** | `Content-Security-Policy` | CSP allows every source (`*`) in `default-src`, `object-src` |
| **MEDIUM** | `X-Frame-Options` | X-Frame-Options has an invalid value: `ALLOWALL` |
| **MEDIUM** | `Referrer-Policy` | Referrer-Policy uses `unsafe-url` and leaks full URLs |
| **LOW** | `X-Content-Type-Options` | X-Content-Type-Options is `sniff`, not `nosniff` |

Eight findings in total: **1 HIGH, 5 MEDIUM, 2 LOW**. The `secure` profile
produces none. Each finding carries the affected header, a short explanation,
and a remediation hint.

Two things worth noticing:

- **`PASS` does not mean secure.** The weak profile passes all nine checks and
  still produces eight findings. The checks confirm the declared profile; the
  findings describe why that profile must never reach production.
- **`--fail-on` is the gate.** Findings do not change the exit status unless
  you ask them to. `--fail-on medium` exits `1` on the weak profile, and the
  JSON and Markdown reports are written anyway.

| Status | Meaning |
|:--|:--|
| `PASS` | The lab matched its declared profile |
| `FAIL` | One or more checks did not match |
| `UNAVAILABLE` | The local response could not be obtained or parsed |

---

## The honesty section

Security tooling attracts impressive-sounding claims. Here is the complete
list of what this lab does not do:

- **No external scanning.** The server binds to `127.0.0.1`; the report talks
  only to that loopback address. No hostnames are resolved.
- **No production audit.** A `PASS` confirms that the local lab behaved as
  declared. It says nothing about a real application.
- **No authentication, TLS, or application logic.** This is a headers lab, not
  a web framework.
- **No safe weak profile.** `weak` is intentionally vulnerable. Never deploy
  it, and do not copy its values into anything real.
- **No universal hardening baseline.** The `secure` values are training
  values. A real deployment needs its own policy and its own review.
- **No private reports.** Reports contain target and environment details.
  Read them before publishing.
- **No scanner or exploit tool.** There is no payload engine, no fuzzing, and
  no target discovery.
- **No browser engine.** The CSP X-Ray models source-list matching and audits
  policy shape. It does not execute scripts, parse HTML, or replace testing in
  a real browser.

If a claim is not in this README or in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md),
the lab does not make it.

---

## Layout

```text
STYX-LAB/
  lab/
    headers.py                  checks, grading, summaries
    report.py                   JSON + Markdown evidence
    tui.py                      terminal control deck
    xray.py                     offline CSP X-Ray engine, probes and audit
    web/security_headers_lab.py local HTTP server and profiles
  tests/                        107 unit and integration tests
  tools/make_assets.py          hero, pipeline, GIF and MP4 from real output
  tools/make_site.py            docs/index.html from the real source
  assets/                       hero, pipeline, demo, divider, logo
  docs/                         architecture, methodology, scenarios, live pipeline
  .github/workflows/tests.yml   Python 3.11–3.13 CI
  .github/workflows/pages.yml   publishes docs/ to GitHub Pages
  CHANGELOG.md
  CONTRIBUTING.md
  ROADMAP.md
  SECURITY.md
```

---

## Questions

Ask about a profile, a finding that looks wrong, or an idea for another
scenario in [Issues](https://github.com/raxwqx/STYX-LAB/issues). Include your
OS, Python version, the exact command, and the output.

---

## Development

```console
$ python3 -m unittest discover -s tests -v   # 107 tests
$ python3 -m compileall -q lab tests
$ python3 tools/make_assets.py               # needs pillow + ffmpeg
$ python3 tools/make_site.py                 # rebuild docs/index.html
```

Every result in this repository was produced by the code in this repository.
There are no placeholder screenshots and no fabricated timings. The asset
script starts the real lab, captures the real output, and stops it again. The
pipeline page pulls its snippets from the live modules with `inspect`, and CI
fails if `docs/index.html` is out of date.

Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request. Keep
experiments local and reproducible, add tests for new behaviour, and never
commit credentials or private data.

---

## License

MIT. See [LICENSE](LICENSE).
