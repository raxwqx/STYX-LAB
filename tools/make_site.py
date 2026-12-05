"""Build the interactive pipeline page in ``docs/``.

    python tools/make_site.py

Every snippet is pulled from the package with ``inspect``, so the page cannot
drift from the code that actually runs. Re-run this script after changing any
of the stages below.
"""

import ast
import inspect
import json
from pathlib import Path
import sys
from textwrap import dedent

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "tools" / "site_template.html"
OUT = ROOT / "docs" / "index.html"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def excerpt(*objects):
    """Source of the given objects, dedented and separated by blank lines."""
    blocks = []
    for obj in objects:
        blocks.append(dedent(inspect.getsource(obj)).strip("\n"))
    return "\n\n\n".join(blocks)


def constant(module, name):
    """Source of a module-level assignment, plus its leading comments."""
    path = Path(module.__file__)
    source = path.read_text(encoding="utf-8")
    lines = source.splitlines()

    for node in ast.parse(source).body:
        targets = []
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        if not any(isinstance(t, ast.Name) and t.id == name for t in targets):
            continue

        start = node.lineno
        while start > 1 and lines[start - 2].lstrip().startswith("#"):
            start -= 1
        return "\n".join(lines[start - 1:node.end_lineno])

    raise SystemExit(f"{name} not found in {path}")


def build_stages():
    from lab import headers, report
    from lab.web import security_headers_lab as server

    return [
        {
            "name": "PROFILE",
            "name_tr": "PROFİL",
            "module": "lab/web/security_headers_lab.py",
            "title": "Three profiles, one mapping",
            "title_tr": "Üç profil, tek eşleme",
            "blurb": (
                "A profile is a dictionary, not a mode switch. The baseline "
                "profile sends none of the five headers, secure sends the "
                "training values, and weak sends five values that are "
                "deliberately wrong. The server reads whichever mapping it was "
                "started with."
            ),
            "blurb_tr": (
                "Profil bir mod anahtarı değil, bir sözlüktür. baseline beş "
                "başlığın hiçbirini göndermez, secure eğitim değerlerini "
                "gönderir, weak ise bilerek yanlış beş değer gönderir. Sunucu "
                "hangi eşlemeyle başlatıldıysa onu okur."
            ),
            "command": (
                "python3 lab/web/security_headers_lab.py "
                "--profile secure --port 8766"
            ),
            "code": "\n\n\n".join(
                constant(server, name)
                for name in ("SECURITY_HEADERS", "WEAK_HEADERS", "PROFILE_HEADERS")
            ),
        },
        {
            "name": "SERVE",
            "name_tr": "SUN",
            "module": "lab/web/security_headers_lab.py",
            "title": "Loopback only, header by header",
            "title_tr": "Yalnızca loopback, başlık başlık",
            "blurb": (
                "The handler binds to 127.0.0.1 and writes the selected mapping "
                "into every response. Cache-Control: no-store is added so a "
                "cached header can never be mistaken for a fresh one."
            ),
            "blurb_tr": (
                "İşleyici 127.0.0.1'e bağlanır ve seçilen eşlemeyi her yanıta "
                "yazar. Cache-Control: no-store eklenir; böylece önbelleğe "
                "alınmış bir başlık taze sanılamaz."
            ),
            "command": (
                "python3 lab/web/security_headers_lab.py "
                "--profile weak --port 8767"
            ),
            "code": excerpt(server.SecurityHeadersHandler._send, server.create_server),
        },
        {
            "name": "INSPECT",
            "name_tr": "İNCELE",
            "module": "lab/report.py",
            "title": "Read the response, not the config",
            "title_tr": "Yapılandırmayı değil yanıtı oku",
            "blurb": (
                "The report asks the running server for /api/headers and "
                "/health, then compares what came back with what the profile "
                "declares. No hostnames are resolved: the base URL is built "
                "from 127.0.0.1 and the port you passed."
            ),
            "blurb_tr": (
                "Rapor çalışan sunucudan /api/headers ve /health ister, sonra "
                "dönen değeri profilin bildirdiğiyle karşılaştırır. Hiçbir ana "
                "bilgisayar adı çözülmez: temel URL 127.0.0.1 ve verdiğiniz "
                "porttan kurulur."
            ),
            "command": "python3 -m lab.report --port 8766",
            "code": excerpt(report._get_json, report.assess),
        },
        {
            "name": "ASSESS",
            "name_tr": "DEĞERLENDİR",
            "module": "lab/headers.py",
            "title": "Nine checks, then the grader",
            "title_tr": "Dokuz kontrol, sonra derecelendirici",
            "blurb": (
                "Exact-match checks ask whether the lab behaved as declared. "
                "The grader asks a different question: are the declared values "
                "safe? That second pass is where a PASS run can still produce "
                "eight findings."
            ),
            "blurb_tr": (
                "Tam eşleşme kontrolleri laboratuvarın tanımlı gibi davranıp "
                "davranmadığını sorar. Derecelendirici başka bir soru sorar: "
                "bildirilen değerler güvenli mi? İkinci geçiş, PASS bir koşunun "
                "yine de sekiz bulgu üretmesinin nedenidir."
            ),
            "command": "python3 -m lab.report --port 8767 --fail-on medium",
            "code": excerpt(headers.analyze),
        },
        {
            "name": "REPORT",
            "name_tr": "RAPOR",
            "module": "lab/report.py",
            "title": "Evidence you can archive",
            "title_tr": "Arşivleyebileceğiniz kanıt",
            "blurb": (
                "The same report is written twice: JSON for machines, Markdown "
                "for people. Both are written before the --fail-on gate decides "
                "the exit status, so a failed run still leaves evidence behind."
            ),
            "blurb_tr": (
                "Aynı rapor iki kez yazılır: makineler için JSON, insanlar için "
                "Markdown. İkisi de --fail-on kapısı çıkış koduna karar vermeden "
                "önce yazılır; başarısız koşu bile kanıt bırakır."
            ),
            "command": "cat reports/latest-assessment.md",
            "code": excerpt(report.to_markdown, report.write_reports),
        },
    ]


def main():
    stages = build_stages()
    template = TEMPLATE.read_text(encoding="utf-8")
    payload = json.dumps(stages, indent=2, ensure_ascii=False)
    if "</script" in payload.lower():
        raise SystemExit("stage data contains a closing script tag")
    html = template.replace("__STAGE_DATA__", payload)
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(stages)} stages)")


if __name__ == "__main__":
    main()
