"""STYX-LAB animated terminal control deck with STYHQ branding."""

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import unicodedata
from http.client import HTTPException
from pathlib import Path
from urllib.request import HTTPRedirectHandler, build_opener


class _NoRedirect(HTTPRedirectHandler):
    """Refuse redirects: the health probe must stay on the chosen port."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = build_opener(_NoRedirect)


def urlopen(url, timeout=None):
    """Loopback fetch that never follows redirects off the chosen target."""
    return _OPENER.open(url, timeout=timeout)

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "lab" / "web" / "security_headers_lab.py"
SCENARIO = ROOT / "docs" / "scenarios" / "web-security-headers.md"
HOST_LABEL = "127.0.0.1"

CYAN = "\033[96m"
BLUE = "\033[94m"
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
DIM = "\033[90m"
MAGENTA = "\033[95m"
RESET = "\033[0m"
APP_VERSION = "1.2.2"

PROFILE_PORTS = {"secure": 8766, "baseline": 8765, "weak": 8767}
MAX_HEALTH_BYTES = 65536

# Characters that occupy no terminal cell and must not count towards box width.
_ZERO_WIDTH = {"\u200b", "\u200c", "\u200d", "\ufe0e", "\ufe0f"}


def _cell_width(character):
    """Return the number of terminal cells one character occupies."""
    if character in _ZERO_WIDTH or unicodedata.combining(character):
        return 0
    return 2 if unicodedata.east_asian_width(character) in ("W", "F") else 1


def display_width(text):
    """Return the number of terminal cells *text* occupies.

    ``len()`` counts code points, so emoji such as 🔒 measure one character but
    render two cells wide. Box borders drift by one column per emoji row unless
    layout math uses display width instead.
    """
    return sum(_cell_width(character) for character in str(text))


def fit(text, width):
    """Truncate or pad *text* to exactly *width* terminal cells."""
    text = str(text)
    kept = []
    used = 0
    for character in text:
        cell = _cell_width(character)
        if used + cell > width:
            break
        kept.append(character)
        used += cell
    return "".join(kept) + " " * (width - used)


def color(text, code):
    if sys.stdout.isatty() and "NO_COLOR" not in os.environ:
        return f"{code}{text}{RESET}"
    return text


def clear():
    if sys.stdout.isatty() and os.environ.get("TERM") != "dumb":
        print("\033[2J\033[H", end="")
    else:
        print("\n")


def animate(message, frames=10):
    symbols = ("◢", "◣", "◤", "◥")
    if not sys.stdout.isatty() or os.environ.get("STYXLAB_NO_ANIMATION"):
        print(f"[*] {message}")
        return
    for index in range(frames):
        print("\r" + color(symbols[index % len(symbols)], CYAN) + " " + message, end="", flush=True)
        time.sleep(0.045)
    print("\r" + color("[OK]", GREEN) + " " + message + " " * 8)


def unlock_splash():
    """Play a short lock-to-unlocked startup sequence in an interactive TTY.

    Non-interactive runs and tests get a concise textual boot notice instead
    of terminal control codes or deliberate delays.
    """
    interactive = (
        sys.stdout.isatty()
        and os.environ.get("TERM") != "dumb"
        and not os.environ.get("STYXLAB_NO_ANIMATION")
    )
    if not interactive:
        print(color("STYHQ // SECURE ACCESS GATE", CYAN))
        print(color("[BOOT] LOCK SEQUENCE SKIPPED (non-interactive mode)", DIM))
        print(color("[READY] STYHQ CONTROL DECK // visual intro only", GREEN))
        return

    terminal_columns = shutil.get_terminal_size((80, 24)).columns
    width = min(max(terminal_columns - 2, 58), 82)
    inner = width - 4
    bar_width = min(28, inner - 12)
    frames = [
        ("🔒", "GATE LOCKED", "Powering the local control deck", 0, CYAN, 0.14),
        ("🔒", "INITIALIZING", "Loading the STYX-LAB interface", 18, CYAN, 0.14),
        ("🔒", "VERIFYING MODULES", "Checking local lab components", 38, BLUE, 0.16),
        ("🔐", "RELEASING LATCH", "Preparing the interface", 58, MAGENTA, 0.16),
        ("🔓", "GATE UNLOCKED", "STYHQ control deck is ready", 82, GREEN, 0.18),
        ("🔓", "ACCESS GRANTED", "Opening the STYX-LAB command center", 100, GREEN, 0.42),
    ]

    def row(text="", code=DIM):
        text = str(text)
        left = max(0, (inner - display_width(text)) // 2)
        payload = fit(" " * left + text, inner)
        print(color("║", CYAN) + " " + color(payload, code) + " " + color("║", CYAN))

    for lock_icon, state, detail, percent, state_color, delay in frames:
        clear()
        print(color("╔" + "═" * (width - 2) + "╗", CYAN))
        row("STYHQ // SECURE ACCESS GATE", CYAN)
        row(f"STYX-LAB v{APP_VERSION}  •  LOCAL-FIRST SECURITY LAB", DIM)
        print(color("╠" + "═" * (width - 2) + "╣", CYAN))
        row()
        row(lock_icon, state_color)
        row(state, state_color)
        row()
        row(detail, CYAN)
        filled = round(bar_width * percent / 100)
        bar = "█" * filled + "░" * (bar_width - filled)
        row(f"[{bar}] {percent:3d}%", GREEN if percent == 100 else CYAN)
        row()
        row("VISUAL INTRO ONLY • NO LOGIN OR AUTH CHECK IS PERFORMED", DIM)
        row("LOCAL CONTROL DECK // 127.0.0.1", DIM)
        print(color("╚" + "═" * (width - 2) + "╝", CYAN))
        time.sleep(delay)

    # Give the open-lock / access-granted state a small readable pause.
    time.sleep(0.18)


def port_open(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.2):
            return True
    except OSError:
        return False


def health(port):
    try:
        with urlopen(f"http://127.0.0.1:{port}/health", timeout=0.6) as response:
            raw = response.read(MAX_HEALTH_BYTES + 1)
            if len(raw) > MAX_HEALTH_BYTES:
                return None
            payload = json.loads(raw.decode("utf-8"))
            if (
                isinstance(payload, dict)
                and response.status == 200
                and payload.get("status") == "ok"
            ):
                profile = payload.get("profile")
                if (
                    isinstance(profile, str)
                    and profile
                    and len(profile) <= 32
                    and profile.isprintable()
                ):
                    return profile
                return "unknown"
    except (OSError, ValueError, HTTPException):
        # URLError/HTTPError are OSError; JSONDecodeError is ValueError;
        # malformed HTTP framing raises http.client.HTTPException.
        pass
    return None


def _status_style(profile):
    """Green only for a recognised lab profile; unknown states stay yellow."""
    if profile in PROFILE_PORTS:
        return GREEN
    if profile:
        return YELLOW
    return DIM


def draw_box(title, lines):
    terminal_width = shutil.get_terminal_size((80, 24)).columns
    width = min(max(terminal_width - 2, 48), 84)
    inner = width - 4
    print(color("╭" + "─" * (width - 2) + "╮", CYAN))
    heading = fit(" " + title + " ", inner)
    print(color("│", CYAN) + " " + color(heading, CYAN) + " " + color("│", CYAN))
    print(color("├" + "─" * (width - 2) + "┤", CYAN))
    for text, code in lines:
        print(color("│", CYAN) + " " + color(fit(text, inner), code) + " " + color("│", CYAN))
    print(color("╰" + "─" * (width - 2) + "╯", CYAN))


def dashboard():
    clear()
    draw_box("STYX-LAB // CYBERSECURITY CONTROL DECK", [
        ("LOCAL-FIRST DEFENSIVE TRAINING PLATFORM", DIM),
        ("", DIM),
        ("   ╭───────────────╮", MAGENTA),
        ("   │    STYHQ      │", MAGENTA),
        ("   │  SECURITY HQ  │", MAGENTA),
        ("   ╰───────────────╯", MAGENTA),
    ])
    def status_line(profile):
        port = PROFILE_PORTS[profile]
        state = health(port)
        shown = state.upper() if state else "OFFLINE"
        return (f"{profile.upper():<8} {HOST_LABEL}:{port}  [{shown}]", _status_style(state))

    draw_box("LIVE STATUS", [
        status_line("secure"),
        status_line("baseline"),
        status_line("weak"),
        (f"PYTHON {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}", CYAN),
        (f"LOCAL TIME {time.strftime('%Y-%m-%d %H:%M:%S')}", DIM),
    ])
    draw_box("COMMAND CENTER", [
        ("[1] Launch secure profile", GREEN),
        ("[2] Launch baseline profile", YELLOW),
        ("[3] Launch weak profile (detection practice)", RED),
        ("[4] Run automated tests", CYAN),
        ("[5] Run local assessment + export reports", CYAN),
        ("[6] Read scenario guide", MAGENTA),
        ("[7] CSP X-Ray (policy decision matrix)", CYAN),
        ("[0] Exit control deck", DIM),
    ])
    return input(color("STYHQ // STYX-LAB", CYAN) + color(" > ", GREEN)).strip()


def pause():
    try:
        input(color("\nPress Enter to return to the control deck...", DIM))
    except (EOFError, KeyboardInterrupt):
        pass


def launch_lab(profile, default_port):
    if not SERVER.is_file():
        print(color(f"Missing server module: {SERVER}", RED))
        pause()
        return
    try:
        raw = input(f"Port [{default_port}]: ").strip()
        port = int(raw) if raw else default_port
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        print(color("Port must be a number from 1 to 65535.", RED))
        pause()
        return
    if port_open(port):
        existing = health(port)
        detail = f"STYX-LAB profile '{existing}' is responding" if existing else "another service may be using this port"
        print(color(f"Port {port} is already in use; {detail}. Choose another port.", YELLOW))
        pause()
        return
    animate(f"Starting {profile.upper()} local profile")
    print(color(f"Local URL: http://127.0.0.1:{port}/", GREEN))
    print(color("Press Ctrl+C to stop the service and return to the panel.", DIM))
    try:
        subprocess.run([sys.executable, str(SERVER), "--profile", profile, "--port", str(port)], cwd=ROOT, check=False)
    except KeyboardInterrupt:
        print(color("\nService stopped.", YELLOW))
    pause()


def run_tests():
    print(color("\nSTYHQ // AUTOMATED QUALITY GATE\n", CYAN))
    result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], cwd=ROOT, check=False)
    print(color("\n[PASS] Test suite passed." if result.returncode == 0 else f"\n[FAIL] Test suite exited with {result.returncode}.", GREEN if result.returncode == 0 else RED))
    pause()


def run_assessment():
    raw = input(f"Local port to assess [{PROFILE_PORTS['secure']}]: ").strip()
    try:
        port = int(raw) if raw else PROFILE_PORTS["secure"]
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        print(color("Port must be a number from 1 to 65535.", RED))
        pause()
        return
    print(color("Assessing loopback only; no remote hosts are contacted.", DIM))
    result = subprocess.run([sys.executable, "-m", "lab.report", "--port", str(port)], cwd=ROOT, check=False)
    if result.returncode == 0:
        print(color("Assessment completed. Review JSON and Markdown evidence in reports/.", GREEN))
    else:
        print(color("Assessment found failures or the local service is unavailable. Review report details.", YELLOW))
    pause()


def open_xray():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from lab.web.security_headers_lab import PROFILE_HEADERS
    from lab.xray import format_result, run_xray as evaluate

    print(color("\nSTYX-LAB // CSP X-RAY\n", CYAN))
    print("Policy source:")
    print("  [1] secure profile")
    print("  [2] weak profile")
    print("  [3] baseline profile")
    print("  [4] paste a custom Content-Security-Policy")
    try:
        choice = input("Choose 1-4 [1]: ").strip() or "1"
        if choice == "4":
            policy = input("Content-Security-Policy: ").strip()
            if not policy:
                print(color("No policy entered.", RED))
                pause()
                return
        elif choice in ("1", "2", "3"):
            profile = {"1": "secure", "2": "weak", "3": "baseline"}[choice]
            policy = PROFILE_HEADERS[profile].get("Content-Security-Policy")
        else:
            print(color("Choose 1-4.", RED))
            pause()
            return
        print()
        print(format_result(evaluate(policy)))
    except ValueError as exc:
        print(color(f"X-Ray error: {exc}", RED))
    pause()


def read_scenario():
    clear()
    if SCENARIO.is_file():
        print(color("STYX-LAB // SCENARIO GUIDE", CYAN))
        print(SCENARIO.read_text(encoding="utf-8"))
    else:
        print(color("Scenario document not found.", RED))
    pause()


USAGE = """STYX-LAB terminal control deck.

usage: styx-lab [-h|--help] [-V|--version]

With no arguments the interactive control deck opens. The deck launches the
local lab profiles, runs the test suite and the assessment, and evaluates
CSP policies with the offline X-Ray. Everything stays on 127.0.0.1.
"""


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args:
        if args in (["-h"], ["--help"]):
            print(USAGE)
            return 0
        if args in (["-V"], ["--version"]):
            print(f"STYX-LAB {APP_VERSION}")
            return 0
        print(f"error: unknown argument(s): {' '.join(args)}", file=sys.stderr)
        print("Try 'styx-lab --help'.", file=sys.stderr)
        return 2
    if not SERVER.is_file():
        print(color("ERROR: Web security module not found.", RED))
        return 1
    unlock_splash()
    while True:
        try:
            choice = dashboard()
            if choice == "1":
                launch_lab("secure", PROFILE_PORTS["secure"])
            elif choice == "2":
                launch_lab("baseline", PROFILE_PORTS["baseline"])
            elif choice == "3":
                launch_lab("weak", PROFILE_PORTS["weak"])
            elif choice == "4":
                run_tests()
            elif choice == "5":
                run_assessment()
            elif choice == "6":
                read_scenario()
            elif choice == "7":
                open_xray()
            elif choice == "0":
                animate("Closing STYHQ control deck", 6)
                print(color("Stay sharp. Stay defensive. STYHQ / STYX-LAB.", GREEN))
                return 0
            else:
                print(color("Unknown option. Choose 0-7.", RED))
                time.sleep(0.8)
        except (KeyboardInterrupt, EOFError):
            print(color("\nSTYX-LAB interface closed.", YELLOW))
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
