"""Load the lessons ledger (lessons.toml) and match its guard rules against commands."""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import subprocess
import tomllib
from typing import Callable

from shellscan import Command, scan

LEDGER = Path(__file__).with_name("lessons.toml")
STAGES = ("doc", "tool", "guard", "gate")
CONDITIONS = (
    "wait-loop",
    "pipe-then-chain",
    "on-main",
    "timeout-before-lock",
    "main-moved",
    "missing-python-module",
    "tail-obsolete-count",
    "lfs-show-redirect",
    "remote-branch-gone",
    "blender-script-under-python",
    "cockpit-checks-dict-index",
    "inline-python-quote-escape",
    "blender-missing-exit-code",
    "pacing-csv-raw-reader",
    "aircraft-tool-cli-args",
    "raw-worktree-add",
)
FSTRING_BSLASH_QUOTE_RE = re.compile(
    r'(?<![A-Za-z0-9_])(?:[rR]?[fF]|[fF][rR])(?:"(?:[^"\\\n]|\\.)*\{[^}\n]*\\"|'
    r"'(?:[^'\\\n]|\\.)*\{[^}\n]*\\')"
)
PACING_CSV_CONTEXT_RE = re.compile(
    r"\b(?:frame_ms|shown_ms|shown_cam_ms|phys_sim_ms|st_terrain_ms|pacing[_-]?trace)\b|pacing[^\s'\"]*\.csv",
    re.I,
)
PACING_CSV_READER_RE = re.compile(r"\bcsv\.(?:DictReader|reader)\s*\(")
PACING_CSV_COMMENT_FILTER_RE = re.compile(
    r"startswith\(\s*['\"]#['\"]\s*\)|lstrip\([^)]*\)\s*\.startswith\(\s*['\"]#['\"]\s*\)"
    r"|\[\s*0\s*\]\s*[!=]=\s*['\"]#['\"]|\bload_trace\b"
)
PACING_CSV_DICT_SKIP_LINE1_RE = re.compile(
    r"(?:\bnext\s*\([^)]+\)|\breadline\s*\(\s*\)|(?:splitlines|readlines)\s*\(\s*\)\s*\[\s*1\s*:).*?\bcsv\.DictReader\s*\(",
    re.S,
)
MISGUESSED_BLENDER_PATH_RE = re.compile(
    r"(?:^|/)tools/(?:(?:check_cockpit_geometry|audit_gear|validate_aircraft)\.py|cockpit_geometry/(?:check_cockpit_geometry|check)\.py)$"
)
BLENDER_ONLY_SCRIPT_RE = re.compile(
    r"(?:^|/)tools/blender/(?:"
    r"(?:check_cockpit_geometry|check_cockpit_fit|audit_gear|audit_control_surfaces|validate_aircraft|skin_closure)\.py"
    r"|(?:build|render|refine)_[^/]+\.py"
    r"|vehicles/[^/]+\.py"
    r")$"
)
LFS_EXT_RE = re.compile(
    r"\.(?:glb|blend|fbx|psd|exr|hdr|tga|dds|ktx2|png|webp|wav|ogg|flac|mp3|ttf|otf)$",
    re.I,
)
LFS_JPG_RE = re.compile(r"\.jpe?g$", re.I)
NON_LFS_EXT_RE = re.compile(
    r"\.(?:import|json|toml|md|txt|py|cs|gd|sh|cmd|bat|cfg|yml|yaml|gdshader|gdshaderinc|glsl|glslinc|tscn|tres|uid|csv|xml|html|css|js)$",
    re.I,
)
SLOW_RE = re.compile(r"\brun_gates\b|\bjobs\.py\b.* wait\b|^sleep\b|^gh (run watch|event)\b")
GUARD_TAG = "[workflow-guard:"


@dataclass
class Guard:
    match: re.Pattern[str]
    message: str
    unless: re.Pattern[str] | None = None
    when: str = ""  # "" or one of CONDITIONS
    unless_env_abs: str = ""  # passes when this variable holds an absolute path
    local_only: bool = False
    block: list[str] = field(default_factory=list)
    allow: list[str] = field(default_factory=list)


@dataclass
class Lesson:
    id: str
    title: str
    stage: str
    since: str
    fix: str
    detect: dict[str, re.Pattern[str]]
    guard: Guard | None


def load(path: Path = LEDGER) -> tuple[list[Lesson], list[dict]]:
    """Return (lessons, retired entries). Raises ValueError/KeyError on a malformed ledger."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    lessons = []
    for raw in data.get("lesson", []):
        g = raw.get("guard")
        guard = None
        if g:
            guard = Guard(
                match=re.compile(g["match"]), message=" ".join(g["message"].split()),
                unless=re.compile(g["unless"]) if g.get("unless") else None,
                when=g.get("when", ""), unless_env_abs=g.get("unless_env_abs", ""),
                local_only=g.get("local_only", False),
                block=g.get("block", []), allow=g.get("allow", []))
        lessons.append(Lesson(
            id=raw["id"], title=raw["title"], stage=raw["stage"], since=str(raw["since"]),
            fix=raw["fix"], guard=guard,
            detect={k: re.compile(v, re.I | re.M) for k, v in raw.get("detect", {}).items()}))
    return lessons, data.get("retired", [])


def _git(where: str, *args: str) -> str | None:
    try:
        p = subprocess.run(["git", "-C", where, *args], capture_output=True, text=True, timeout=5,
                           env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except subprocess.TimeoutExpired:
        return None
    return p.stdout.strip() if p.returncode == 0 else None


def _same_repository(cwd: str | None, project: Path) -> bool:
    if not cwd or not Path(cwd).is_dir():
        return False
    common = ("rev-parse", "--path-format=absolute", "--git-common-dir")
    mine = _git(cwd, *common)
    return mine is not None and mine == _git(str(project), *common)


def current_branch(cwd: str | None, project: Path) -> str | None:
    """Branch of cwd when it belongs to the same repository as project, else None."""
    return _git(cwd, "branch", "--show-current") if _same_repository(cwd, project) else None


def lacks_main(cwd: str | None, commit: str, project: Path) -> bool:
    """True unless `commit` contains the main branch as it is on the server now.

    Asks the server, because origin/main is only as new as the last fetch. A directory that cannot be
    followed (None) counts as this repository. Without an answer the command passes: `gh` needs the network too.
    """
    if cwd is not None and not _same_repository(cwd, project):
        return False
    answer = _git(str(project), "ls-remote", "origin", "refs/heads/main")
    if not answer:
        return False
    # Fails as well when main or the commit is not fetched yet: then nobody has tested them together.
    return _git(str(project), "merge-base", "--is-ancestor", answer.split()[0], commit) is None


def remote_branch_absent(cwd: str | None, branch: str, project: Path) -> bool:
    """True when `refs/heads/<branch>` does not exist on origin (e.g. auto-deleted by GitHub on merge).

    Fails open (False) for other repositories or when the network / ls-remote check fails.
    """
    if cwd is not None and not _same_repository(cwd, project):
        return False
    target = branch.removeprefix("refs/heads/")
    if not target or target.startswith("refs/") or any(ch in target for ch in "*?["):
        return False
    try:
        p = subprocess.run(
            ["git", "-C", str(project), "ls-remote", "--exit-code", "--heads", "origin", f"refs/heads/{target}"],
            capture_output=True, text=True, timeout=5,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
    except subprocess.TimeoutExpired:
        return False
    return p.returncode == 2


def _deleted_origin_branches(argv: list[str]) -> list[str]:
    """Branch names deleted on origin by a `git [-C dir] push ...` invocation."""
    args = argv[1:]
    k = 0
    while k < len(args) and args[k].startswith("-"):
        k += 2 if args[k] in ("-C", "-c", "--git-dir", "--work-tree") else 1
    if k >= len(args) or args[k] != "push":
        return []
    delete_flag = False
    positionals: list[str] = []
    i = k + 1
    while i < len(args):
        a = args[i]
        if a == "--":
            positionals.extend(args[i + 1:])
            break
        if a in ("--dry-run", "-n", "--tags"):
            return []
        if a in ("--delete", "-d"):
            delete_flag = True
        elif a in ("-o", "--push-option", "--repo", "--receive-pack", "--exec"):
            i += 2
            continue
        elif not a.startswith("-"):
            positionals.append(a)
        i += 1
    if len(positionals) < 2:
        return []
    remote, specs = positionals[0], positionals[1:]
    if remote != "origin" and "github.com" not in remote:
        return []
    deleted: list[str] = []
    for spec in specs:
        if delete_flag:
            if not spec.startswith("refs/tags/"):
                deleted.append(spec.lstrip(":"))
        elif spec.startswith(":") and len(spec) > 1 and not spec.startswith(":refs/tags/"):
            deleted.append(spec[1:])
    return [b for b in deleted if b]


def _python_inline_code(cmd: Command) -> tuple[list[str], str]:
    """Return (python_flags, inline_code) for `python3 [-flags] (-c <code> | - <<HEREDOC)`."""
    flags: list[str] = []
    code = cmd.stdin
    k = 1
    while k < len(cmd.argv) and cmd.argv[k].startswith("-") and cmd.argv[k] != "-":
        arg = cmd.argv[k]
        if arg == "-c":
            if k + 1 < len(cmd.argv):
                code = cmd.argv[k + 1] + ("\n" + code if code else "")
            break
        if arg == "-m":
            break
        flags.append(arg)
        k += 2 if arg in ("-W", "-X") else 1
    return flags, code


def _python_script_and_args(cmd: Command) -> tuple[str, list[str]]:
    """First script path and its trailing args for `python3 <script> [args...]`, else ('', [])."""
    k = 1
    while k < len(cmd.argv):
        arg = cmd.argv[k]
        if arg in ("-c", "-m", "-"):
            return "", []
        if arg in ("-W", "-X", "--check-hash-based-pycs"):
            k += 2
            continue
        if arg.startswith("-"):
            k += 1
            continue
        return arg, cmd.argv[k + 1:]
    return "", []


def _python_script_arg(cmd: Command) -> str:
    """First script path passed to `python3 <script>`, or empty for `-c`, `-m`, `-`, or none."""
    return _python_script_and_args(cmd)[0]


def _blender_python_script_and_args(argv: list[str]) -> tuple[str, list[str]]:
    """Script path passed to `blender ... (-P|--python) <script> [-- <args...>]` and its args."""
    args = argv[1:]
    sep = args.index("--") if "--" in args else len(args)
    pre, post = args[:sep], args[sep + 1:]
    script = ""
    i = 0
    while i < len(pre):
        a = pre[i]
        if a in ("-P", "--python") and i + 1 < len(pre):
            script = pre[i + 1]
            i += 2
            continue
        if a.startswith("--python="):
            script = a.split("=", 1)[1]
        elif a.startswith("-P") and len(a) > 2:
            script = a[2:]
        i += 1
    return script, post


def _has_flag(args: list[str], flag: str) -> bool:
    return any(a == flag or a.startswith(flag + "=") for a in args)


def _has_bulk_var(args: list[str]) -> bool:
    return any(a in ("$@", "$*") or a.startswith("${") for a in args)


def _hits(guard: Guard, cmd: Command, branch_of: Callable[[str | None], str | None] | None,
          stale: Callable[[str | None, str], bool] | None = None, before: list[Command] | None = None,
          remote_absent: Callable[[str | None, str], bool] | None = None) -> bool:
    text = cmd.text
    if not guard.match.search(text) or (guard.unless and guard.unless.search(text)):
        return False
    if guard.local_only and cmd.remote:
        return False
    if guard.unless_env_abs:
        value = cmd.env.get(guard.unless_env_abs, "")
        if value.startswith(("/", "~", "$")):  # a leading variable is assumed to be absolute
            return False
    if guard.when == "wait-loop":
        return cmd.in_wait_loop
    if guard.when == "pipe-then-chain":
        return cmd.pipe_then_chain
    if guard.when == "timeout-before-lock":  # flock -n and -w limit the wait on their own
        return bool(re.search(r"\btimeout\b.*\bflock\b(?!.* -(?:n|w|-nonblock|-wait|-timeout)\b)", cmd.limits))
    if guard.when == "on-main":
        where = cmd.cwd
        m = re.match(r"git -C (\S+)", text)
        if m:
            where = m.group(1)
        return branch_of is not None and not cmd.remote and branch_of(where) == "main"
    if guard.when == "main-moved":
        if cmd.remote:
            return False
        targets_this_repo = bool(re.search(r" (-R|--repo)[ =](?:\S*/)?iron-skies(?:\.git)?(?: |$)", text))
        if not targets_this_repo and cmd.cwd is not None and branch_of is not None and branch_of(cmd.cwd) is None:
            return False
        m = re.search(r" --match-head-commit[ =]([0-9a-f]{40})\b", text)
        if not m or any(SLOW_RE.search(c.text) for c in before or []):
            return True  # nothing to compare, or main can move while the earlier part runs
        return stale is not None and stale(None if targets_this_repo else cmd.cwd, m.group(1))
    if guard.when == "missing-python-module":
        flags, code = _python_inline_code(cmd)
        if not code:
            return False
        stmt = r"(?:^|[;\n])[ \t]*(?:from[ \t]+|import[ \t]+(?:[A-Za-z0-9_., \t]+,[ \t]*)?)"
        if not re.search(r"\btry\s*:", code) and re.search(stmt + r"(?:pyproj|scipy|cv2)\b", code):
            return True
        if any("I" in f or "s" in f for f in flags) and "sys.path" not in code:
            return bool(re.search(stmt + r"(?:numpy|rasterio|shapely|osmium)\b", code))
        return False
    if guard.when == "blender-script-under-python":
        script = _python_script_arg(cmd)
        if not script:
            return False
        if MISGUESSED_BLENDER_PATH_RE.search(script):
            return True
        if BLENDER_ONLY_SCRIPT_RE.search(script):
            if script.endswith(("_skin.py", "_atlas.py")):
                return False
            if any(a == "--gen-maps-dir" or a.startswith("--gen-maps-dir=") for a in cmd.argv):
                return False
            return True
        return False
    if guard.when == "cockpit-checks-dict-index":
        _, code = _python_inline_code(cmd)
        if not code or "cockpit_geometry" not in code:
            return False
        if re.search(r"""\[['"]checks['"]\]\s*=""", code):
            return False
        return bool(re.search(r"""(?:\[['"]checks['"]\]|\.get\(\s*['"]checks['"]\s*\))\s*\[['"][A-Za-z_][A-Za-z0-9_]*['"]\]""", code))
    if guard.when == "inline-python-quote-escape":
        _, code = _python_inline_code(cmd)
        if not code or not FSTRING_BSLASH_QUOTE_RE.search(code):
            return False
        try:
            compile(code, "<inline>", "exec")
        except SyntaxError:
            return True
        return False
    if guard.when == "blender-missing-exit-code":
        args = cmd.argv[1:]
        nonzero_exit_code = False
        i = 0
        while i < len(args):
            a = args[i]
            if a == "--":
                break
            if a == "--python-exit-code" and i + 1 < len(args):
                val = args[i + 1]
                nonzero_exit_code = bool(re.fullmatch(r"[1-9]\d*", val) and int(val) <= 255)
                i += 2
                continue
            if a.startswith("--python-exit-code="):
                val = a.split("=", 1)[1]
                nonzero_exit_code = bool(re.fullmatch(r"[1-9]\d*", val) and int(val) <= 255)
                i += 1
                continue
            if (a in ("-P", "--python", "--python-expr", "--python-text")
                    or a.startswith(("-P", "--python=", "--python-expr=", "--python-text="))):
                if not nonzero_exit_code:
                    return True
                i += 2 if a in ("-P", "--python", "--python-expr", "--python-text") else 1
                continue
            i += 1
        return False
    if guard.when == "pacing-csv-raw-reader":
        _, code = _python_inline_code(cmd)
        if not code or not PACING_CSV_READER_RE.search(code) or not PACING_CSV_CONTEXT_RE.search(code):
            return False
        if PACING_CSV_COMMENT_FILTER_RE.search(code) or PACING_CSV_DICT_SKIP_LINE1_RE.search(code):
            return False
        return True
    if guard.when == "aircraft-tool-cli-args":
        prog = os.path.basename(cmd.argv[0]) if cmd.argv else ""
        if prog == "blender":
            script, sargs = _blender_python_script_and_args(cmd.argv)
            if not script:
                return False
            name = os.path.basename(script)
            if name == "check_cockpit_geometry.py":
                if any(a in ("-h", "--help") for a in sargs) or _has_bulk_var(sargs):
                    return False
                return not _has_flag(sargs, "--aircraft")
            if name == "validate_aircraft.py":
                if any(a in ("-h", "--help") for a in sargs) or _has_bulk_var(sargs):
                    return False
                return not all(_has_flag(sargs, f) for f in ("--glb", "--id", "--span", "--length"))
            return False
        if prog in ("python", "python3"):
            script, sargs = _python_script_and_args(cmd)
            if not script:
                return False
            name = os.path.basename(script)
            if name == "blueprint_score.py":
                if any(a in ("-h", "--help") for a in sargs) or _has_bulk_var(sargs):
                    return False
                return not _has_flag(sargs, "--aircraft")
            if name == "measure_windscreen_geometry.py":
                return _has_flag(sargs, "--aircraft")
        return False
    if guard.when == "tail-obsolete-count":
        args = cmd.argv[1:]
        i, has_obsolete, other_flags, files = 0, False, False, []
        while i < len(args):
            a = args[i]
            if a == "--":
                files.extend(args[i + 1:])
                break
            if a in ("-n", "-c", "-s", "--lines", "--bytes", "--pid", "--sleep-interval", "--max-unchanged-stats"):
                other_flags = True
                i += 2
                continue
            if re.fullmatch(r"[-+]\d+[bckmKMG]?[fF]?", a):
                has_obsolete = True
            elif a.startswith("-"):
                other_flags = True
            else:
                files.append(a)
            i += 1
        if not has_obsolete:
            return False
        return other_flags or len(files) >= 2 or any(any(ch in f for ch in "*?[") for f in files)
    if guard.when == "lfs-show-redirect":
        if cmd.piped or cmd.stdout_redirect in ("", "/dev/null"):
            return False
        # Locate `show` subcommand and its `<rev>:<path>` operand.
        args = cmd.argv[1:]
        k = 0
        while k < len(args) and args[k].startswith("-"):
            k += 2 if args[k] in ("-C", "-c", "--git-dir", "--work-tree") else 1
        if k >= len(args) or args[k] != "show":
            return False
        operands = [a for a in args[k + 1:] if not a.startswith("-")]
        rev_path = next((a for a in operands if ":" in a), "")
        if not rev_path:
            return False
        repo_path = rev_path.split(":", 1)[1]
        if repo_path.startswith(("docs/media/", "game/assets/terrain/")) or NON_LFS_EXT_RE.search(repo_path):
            return False
        if LFS_EXT_RE.search(repo_path) or LFS_EXT_RE.search(cmd.stdout_redirect):
            return True
        if LFS_JPG_RE.search(repo_path) or (LFS_JPG_RE.search(cmd.stdout_redirect) and not repo_path.startswith("docs/")):
            return not repo_path.startswith(("docs/media/", "game/assets/terrain/"))
        return False
    if guard.when == "raw-worktree-add":
        if cmd.remote:
            return False
        where = cmd.cwd
        args = cmd.argv[1:]
        k = 0
        while k < len(args) and args[k].startswith("-"):
            if args[k] == "-C" and k + 1 < len(args):
                target = args[k + 1]
                where = (
                    os.path.normpath(os.path.join(where, target))
                    if where and not os.path.isabs(target)
                    else target
                )
                k += 2
                continue
            k += 2 if args[k] in ("-c", "--git-dir", "--work-tree") else 1
        if where is not None and branch_of is not None and branch_of(where) is None:
            return False
        return True
    if guard.when == "remote-branch-gone":
        if cmd.remote or remote_absent is None:
            return False
        where = cmd.cwd
        m = re.match(r"git -C (\S+)", text)
        if m:
            where = m.group(1)
        if where is not None and branch_of is not None and branch_of(where) is None:
            return False
        branches = _deleted_origin_branches(cmd.argv)
        return bool(branches) and any(remote_absent(where, b) for b in branches)
    return True


def violations(command: str, lessons: list[Lesson], cwd: str | None = None,
               branch_of: Callable[[str | None], str | None] | None = None,
               stale: Callable[[str | None, str], bool] | None = None,
               remote_absent: Callable[[str | None, str], bool] | None = None) -> list[tuple[Lesson, str]]:
    """Lessons whose guard rule the command breaks, each once, with the offending part."""
    found: dict[str, tuple[Lesson, str]] = {}
    commands = scan(command, cwd)
    for i, cmd in enumerate(commands):
        for lesson in lessons:
            if (lesson.guard and lesson.id not in found
                    and _hits(lesson.guard, cmd, branch_of, stale, commands[:i], remote_absent)):
                found[lesson.id] = (lesson, cmd.text[:160])
    return list(found.values())
