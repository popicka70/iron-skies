"""UI frontends for the Iron Skies Linux automated installer.

Supports:
  * Zenity (GTK — Ubuntu, Mint, Pop!_OS, Fedora, GNOME, XFCE, Cinnamon)
  * KDialog (Qt — KDE Plasma, SteamOS / Steam Deck)
  * Interactive terminal (SSH, servers, or desktops without zenity/kdialog)
  * Silent / non-interactive CLI (--yes)
"""

from __future__ import annotations

import getpass
import os
import shutil
import subprocess
import sys
import threading
from typing import Callable, Sequence


class UserCancelledError(Exception):
    """Raised when the user clicks Cancel or aborts interactive setup."""


class ProgressReporter:
    """Thread-safe progress sink passed to installer operations."""

    def __init__(self, on_update: Callable[[float, str, str], None], check_cancelled: Callable[[], bool] | None = None):
        self._on_update = on_update
        self._check_cancelled = check_cancelled

    def update(self, fraction: float, headline: str, detail: str = "") -> None:
        if self._check_cancelled is not None and self._check_cancelled():
            raise UserCancelledError("Setup was cancelled by the user.")
        clamped = max(0.0, min(1.0, fraction))
        self._on_update(clamped, headline, detail)

    def check_cancelled(self) -> None:
        if self._check_cancelled is not None and self._check_cancelled():
            raise UserCancelledError("Setup was cancelled by the user.")


class InstallerUI:
    """Abstract UI interface implemented by GUI, terminal, and silent frontends."""

    name = "base"
    interactive = True

    def info(self, title: str, message: str) -> None:
        raise NotImplementedError

    def error(self, title: str, message: str) -> None:
        raise NotImplementedError

    def confirm(self, title: str, message: str, default: bool = True) -> bool:
        raise NotImplementedError

    def choose_one(self, title: str, prompt: str, choices: Sequence[tuple[str, str, str]], default_key: str) -> str:
        """choices: list of (key, label, description). Returns selected key."""
        raise NotImplementedError

    def choose_directory(self, title: str, initial_dir: str) -> str:
        raise NotImplementedError

    def prompt_secret(self, title: str, message: str) -> str | None:
        raise NotImplementedError

    def run_with_progress(self, title: str, work: Callable[[ProgressReporter], object]) -> object:
        raise NotImplementedError


class SilentUI(InstallerUI):
    name = "silent"
    interactive = False

    def info(self, title: str, message: str) -> None:
        print(f"==> {title}\n{message}", flush=True)

    def error(self, title: str, message: str) -> None:
        print(f"ERROR [{title}]: {message}", file=sys.stderr, flush=True)

    def confirm(self, title: str, message: str, default: bool = True) -> bool:
        return default

    def choose_one(self, title: str, prompt: str, choices: Sequence[tuple[str, str, str]], default_key: str) -> str:
        return default_key

    def choose_directory(self, title: str, initial_dir: str) -> str:
        return initial_dir

    def prompt_secret(self, title: str, message: str) -> str | None:
        return None

    def run_with_progress(self, title: str, work: Callable[[ProgressReporter], object]) -> object:
        last_line = ""

        def on_update(frac: float, headline: str, detail: str) -> None:
            nonlocal last_line
            pct = int(round(frac * 100))
            line = f"[{pct:3d}%] {headline}" + (f" — {detail}" if detail else "")
            if line != last_line:
                print(line, flush=True)
                last_line = line

        return work(ProgressReporter(on_update))


class TerminalUI(InstallerUI):
    name = "terminal"
    interactive = True

    def info(self, title: str, message: str) -> None:
        print(f"\n=== {title} ===\n{message}\n", flush=True)

    def error(self, title: str, message: str) -> None:
        print(f"\n!!! {title} !!!\n{message}\n", file=sys.stderr, flush=True)

    def confirm(self, title: str, message: str, default: bool = True) -> bool:
        suffix = "[Y/n]" if default else "[y/N]"
        print(f"\n{title}\n{message}")
        while True:
            try:
                raw = input(f"Proceed? {suffix}: ").strip().lower()
            except EOFError:
                return default
            if not raw:
                return default
            if raw in ("y", "yes"):
                return True
            if raw in ("n", "no"):
                return False
            print("Please answer y or n.")

    def choose_one(self, title: str, prompt: str, choices: Sequence[tuple[str, str, str]], default_key: str) -> str:
        print(f"\n=== {title} ===\n{prompt}\n")
        default_idx = 1
        for idx, (key, label, desc) in enumerate(choices, 1):
            if key == default_key:
                default_idx = idx
            marker = " (default)" if key == default_key else ""
            print(f"  {idx}) {label}{marker}")
            if desc:
                print(f"     {desc}")
        print("  q) Cancel")
        while True:
            try:
                raw = input(f"\nChoose [1-{len(choices)}, default {default_idx}]: ").strip().lower()
            except EOFError:
                return default_key
            if not raw:
                return default_key
            if raw in ("q", "quit", "cancel"):
                raise UserCancelledError("Cancelled by user.")
            if raw.isdigit():
                n = int(raw)
                if 1 <= n <= len(choices):
                    return choices[n - 1][0]
            print(f"Please enter a number between 1 and {len(choices)} (or q to cancel).")

    def choose_directory(self, title: str, initial_dir: str) -> str:
        print(f"\n{title}")
        try:
            raw = input(f"Install directory [{initial_dir}]: ").strip()
        except EOFError:
            return initial_dir
        return os.path.expanduser(raw) if raw else initial_dir

    def prompt_secret(self, title: str, message: str) -> str | None:
        print(f"\n=== {title} ===\n{message}")
        try:
            token = getpass.getpass("GitHub Personal Access Token (leave empty to cancel): ").strip()
            return token or None
        except (EOFError, KeyboardInterrupt):
            return None

    def run_with_progress(self, title: str, work: Callable[[ProgressReporter], object]) -> object:
        print(f"\n==> {title}", flush=True)
        is_tty = sys.stdout.isatty()
        last_plain = ""

        def on_update(frac: float, headline: str, detail: str) -> None:
            nonlocal last_plain
            pct = int(round(frac * 100))
            if is_tty:
                bars = int(round(frac * 24))
                bar = "#" * bars + "-" * (24 - bars)
                msg = f"\r[{bar}] {pct:3d}%  {headline}" + (f" ({detail})" if detail else "")
                print(msg[:118].ljust(118), end="", flush=True)
            else:
                line = f"[{pct:3d}%] {headline}" + (f" — {detail}" if detail else "")
                if line != last_plain:
                    print(line, flush=True)
                    last_plain = line

        try:
            return work(ProgressReporter(on_update))
        finally:
            if is_tty:
                print(flush=True)


class ZenityUI(InstallerUI):
    name = "zenity"
    interactive = True

    def _run(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["zenity", *args], text=True, capture_output=True, check=False)

    def info(self, title: str, message: str) -> None:
        self._run(["--info", f"--title={title}", f"--text={message}", "--width=480", "--no-markup"])

    def error(self, title: str, message: str) -> None:
        self._run(["--error", f"--title={title}", f"--text={message}", "--width=500", "--no-markup"])

    def confirm(self, title: str, message: str, default: bool = True) -> bool:
        res = self._run(["--question", f"--title={title}", f"--text={message}", "--width=480", "--no-markup"])
        return res.returncode == 0

    def choose_one(self, title: str, prompt: str, choices: Sequence[tuple[str, str, str]], default_key: str) -> str:
        args = [
            "--list",
            "--radiolist",
            f"--title={title}",
            f"--text={prompt}",
            "--width=680",
            "--height=360",
            "--column=Select",
            "--column=Key",
            "--column=Option",
            "--column=Details",
            "--hide-column=2",
            "--print-column=2",
        ]
        for key, label, desc in choices:
            args.extend(["TRUE" if key == default_key else "FALSE", key, label, desc])
        res = self._run(args)
        if res.returncode != 0:
            raise UserCancelledError("Cancelled by user.")
        picked = res.stdout.strip()
        if not picked:
            raise UserCancelledError("Cancelled by user.")
        return picked

    def choose_directory(self, title: str, initial_dir: str) -> str:
        existing_parent = initial_dir
        while existing_parent and not os.path.isdir(existing_parent):
            parent = os.path.dirname(existing_parent)
            if parent == existing_parent:
                break
            existing_parent = parent
        args = [
            "--file-selection",
            "--directory",
            f"--title={title}",
            f"--filename={existing_parent.rstrip('/')}/",
        ]
        res = self._run(args)
        if res.returncode != 0:
            raise UserCancelledError("Cancelled by user.")
        chosen = res.stdout.strip()
        if not chosen:
            return initial_dir
        if os.path.basename(chosen) != "iron-skies" and not os.path.isfile(os.path.join(chosen, "iron-skies.x86_64")):
            chosen = os.path.join(chosen, "iron-skies")
        return chosen

    def prompt_secret(self, title: str, message: str) -> str | None:
        res = self._run(["--entry", "--hide-text", f"--title={title}", f"--text={message}", "--width=500"])
        if res.returncode != 0:
            return None
        val = res.stdout.strip()
        return val or None

    def run_with_progress(self, title: str, work: Callable[[ProgressReporter], object]) -> object:
        proc = subprocess.Popen(
            [
                "zenity",
                "--progress",
                f"--title={title}",
                "--text=Preparing setup...",
                "--percentage=0",
                "--auto-close",
                "--width=520",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
        )

        cancelled = threading.Event()
        lock = threading.Lock()

        def is_cancelled() -> bool:
            if cancelled.is_set():
                return True
            if proc.poll() is not None and proc.returncode != 0:
                cancelled.set()
                return True
            return False

        def on_update(frac: float, headline: str, detail: str) -> None:
            if is_cancelled():
                raise UserCancelledError("Cancelled by user.")
            pct = min(99, max(0, int(round(frac * 100))))
            status_line = headline + (f" — {detail}" if detail else "")
            status_line = status_line.replace("\n", " ")
            with lock:
                if proc.stdin is not None and proc.poll() is None:
                    try:
                        proc.stdin.write(f"{pct}\n# {status_line}\n")
                        proc.stdin.flush()
                    except BrokenPipeError:
                        cancelled.set()
                        raise UserCancelledError("Cancelled by user.") from None

        try:
            result = work(ProgressReporter(on_update, check_cancelled=is_cancelled))
            with lock:
                if proc.stdin is not None and proc.poll() is None:
                    try:
                        proc.stdin.write("100\n# Complete!\n")
                        proc.stdin.flush()
                    except BrokenPipeError:
                        pass
            return result
        finally:
            try:
                if proc.stdin is not None:
                    proc.stdin.close()
            except OSError:
                pass
            if proc.poll() is None:
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.terminate()


class KDialogUI(InstallerUI):
    name = "kdialog"
    interactive = True

    def _run(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["kdialog", *args], text=True, capture_output=True, check=False)

    def info(self, title: str, message: str) -> None:
        self._run(["--title", title, "--msgbox", message])

    def error(self, title: str, message: str) -> None:
        self._run(["--title", title, "--error", message])

    def confirm(self, title: str, message: str, default: bool = True) -> bool:
        res = self._run(["--title", title, "--yesno", message])
        return res.returncode == 0

    def choose_one(self, title: str, prompt: str, choices: Sequence[tuple[str, str, str]], default_key: str) -> str:
        args = ["--title", title, "--radiolist", prompt]
        for key, label, desc in choices:
            full_label = f"{label} — {desc}" if desc else label
            args.extend([key, full_label, "on" if key == default_key else "off"])
        res = self._run(args)
        if res.returncode != 0:
            raise UserCancelledError("Cancelled by user.")
        picked = res.stdout.strip()
        if not picked:
            raise UserCancelledError("Cancelled by user.")
        return picked

    def choose_directory(self, title: str, initial_dir: str) -> str:
        res = self._run(["--title", title, "--getexistingdirectory", os.path.dirname(initial_dir) or os.path.expanduser("~")])
        if res.returncode != 0:
            raise UserCancelledError("Cancelled by user.")
        chosen = res.stdout.strip()
        if not chosen:
            return initial_dir
        if os.path.basename(chosen) != "iron-skies" and not os.path.isfile(os.path.join(chosen, "iron-skies.x86_64")):
            chosen = os.path.join(chosen, "iron-skies")
        return chosen

    def prompt_secret(self, title: str, message: str) -> str | None:
        res = self._run(["--title", title, "--password", message])
        if res.returncode != 0:
            return None
        val = res.stdout.strip()
        return val or None

    def run_with_progress(self, title: str, work: Callable[[ProgressReporter], object]) -> object:
        qdbus = shutil.which("qdbus6") or shutil.which("qdbus")
        dbus_ref = ""
        if qdbus:
            res = self._run(["--title", title, "--progressbar", "Preparing setup...", "100"])
            if res.returncode == 0:
                dbus_ref = res.stdout.strip()

        if not dbus_ref or not qdbus:
            return TerminalUI().run_with_progress(title, work)

        parts = dbus_ref.split()

        def dbus_call(*call_args: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run([qdbus, *parts, *call_args], text=True, capture_output=True, check=False)

        dbus_call("showCancelButton", "true")

        def is_cancelled() -> bool:
            r = dbus_call("wasCancelled")
            return r.returncode == 0 and r.stdout.strip().lower() == "true"

        def on_update(frac: float, headline: str, detail: str) -> None:
            if is_cancelled():
                raise UserCancelledError("Cancelled by user.")
            pct = min(100, max(0, int(round(frac * 100))))
            label = headline + (f" — {detail}" if detail else "")
            dbus_call("Set", "", "value", str(pct))
            dbus_call("setLabelText", label)

        try:
            return work(ProgressReporter(on_update, check_cancelled=is_cancelled))
        finally:
            dbus_call("close")


def select_ui(force_cli: bool = False, non_interactive: bool = False) -> InstallerUI:
    if non_interactive:
        return SilentUI()
    if force_cli:
        return TerminalUI()

    has_display = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    if not has_display:
        return TerminalUI()

    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    has_zenity = shutil.which("zenity") is not None
    has_kdialog = shutil.which("kdialog") is not None

    if "kde" in desktop or "plasma" in desktop:
        if has_kdialog:
            return KDialogUI()
        if has_zenity:
            return ZenityUI()
    else:
        if has_zenity:
            return ZenityUI()
        if has_kdialog:
            return KDialogUI()

    return TerminalUI()
