import ast
from pathlib import Path
import unittest

from lab import __version__
from lab.tui import APP_VERSION
from lab.web.security_headers_lab import VERSION

ROOT = Path(__file__).resolve().parents[1]


class ProjectStructureTests(unittest.TestCase):
    def test_required_files_exist(self):
        required = [
            "README.md", "README_TR.md", "LICENSE", "SECURITY.md", "CONTRIBUTING.md",
            "CHANGELOG.md", ".gitignore", "pyproject.toml", "CITATION.cff",
            "ROADMAP.md", "install-to-repo.sh", "assets/styx-lab-logo.png",
            "docs/ARCHITECTURE.md", ".github/FUNDING.yml", ".github/workflows/tests.yml",
            "docs/methodology/README.md", "docs/scenarios/TEMPLATE.md",
            "docs/scenarios/web-security-headers.md", "lab/__init__.py",
            "lab/headers.py", "lab/web/__init__.py", "lab/web/security_headers_lab.py",
            "lab/report.py", "lab/tui.py", "lab/xray.py", "tests/test_headers.py",
            "tests/test_tui.py", "tests/test_project_structure.py",
            "tests/test_security_headers_lab.py", "tests/test_report.py",
            "tests/test_xray.py", "tools/make_site.py", "tools/site_template.html",
            "tools/make_assets.py", "docs/index.html", "docs/ARCHITECTURE.md",
            "assets/hero.svg", "assets/pipeline.svg", "assets/divider.svg",
            "assets/demo.gif", "assets/demo.mp4", "assets/styx-mark.png",
        ]
        for name in required:
            with self.subTest(path=name):
                self.assertTrue((ROOT / name).is_file(), f"Missing: {name}")

    def test_all_python_sources_parse(self):
        ignored = {".git", "__pycache__", ".venv", "venv"}
        sources = [
            path for path in ROOT.rglob("*.py")
            if not any(part in ignored for part in path.parts)
        ]
        self.assertTrue(sources, "No Python source files found")
        for path in sources:
            with self.subTest(path=str(path.relative_to(ROOT))):
                ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

    def test_release_versions_are_consistent(self):
        self.assertEqual(__version__, "1.2.0")
        self.assertEqual(VERSION, __version__)
        self.assertEqual(APP_VERSION, __version__)
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        citation = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
        self.assertIn(f'version = "{__version__}"', pyproject)
        self.assertIn(f"version: {__version__}", citation)
        self.assertIn('styx-lab-xray = "lab.xray:main"', pyproject)

    def test_install_script_covers_every_referenced_file(self):
        script = (ROOT / "install-to-repo.sh").read_text(encoding="utf-8")
        for name in (
            "README_TR.md",
            "assets/styx-lab-logo.png",
            "assets/hero.svg",
            "assets/pipeline.svg",
            "assets/demo.gif",
            "assets/demo.mp4",
            "assets/divider.svg",
            "assets/styx-mark.png",
            ".github/FUNDING.yml",
            "install-to-repo.sh",
            "lab/xray.py",
            "tests/test_xray.py",
            "tools/make_assets.py",
            "tools/make_site.py",
            "tools/site_template.html",
            "docs/index.html",
        ):
            with self.subTest(path=name):
                self.assertIn(name, script, f"install-to-repo.sh omits {name}")

    def test_readme_describes_real_features(self):
        for name in ("README.md", "README_TR.md"):
            readme = (ROOT / name).read_text(encoding="utf-8")
            for phrase in (
                "lab/tui.py",
                "lab.report",
                "127.0.0.1",
                "unittest",
                "weak",
                "--fail-on",
                "lab.xray",
                "X-Ray",
            ):
                with self.subTest(path=name, phrase=phrase):
                    self.assertIn(phrase, readme)

    def test_generated_site_contains_the_xray_lab(self):
        page = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        for snippet in (
            'id="xray"',
            "xray-data",
            "X-Ray",
            "Attack probes blocked",
        ):
            with self.subTest(snippet=snippet):
                self.assertIn(snippet, page)


if __name__ == "__main__":
    unittest.main()
