"""Split a Bash command line into the simple commands it runs.

The workflow guard matches rules against real commands, so text inside heredocs, comments,
commit messages and other quoted arguments must not count. This is a small scanner, not a full
shell: when it cannot follow something it yields less, and the guard then lets the command pass.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import os
import re
import shlex

ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\+?=")
KEYWORDS = {"do", "then", "else", "elif", "if", "!", "{", "}", "time", "while", "until", "done", "fi"}
SHELLS = {"bash", "sh", "zsh", "dash"}
MAX_DEPTH = 6
HEREDOC_RE = re.compile(r"""<<(?P<tabs>-?)[ \t]*(?:'(?P<sq>[^'\n]+)'|"(?P<dq>[^"\n]+)"|\\?(?P<bare>[A-Za-z_][\w.-]*))""")


@dataclass
class Command:
    """One simple command with the context the guard rules need."""

    argv: list[str]
    env: dict[str, str] = field(default_factory=dict)
    in_wait_loop: bool = False  # condition or body of while/until
    piped: bool = False  # its output goes into a pipe
    pipe_then_chain: bool = False  # ... and `&&` follows that pipeline, without pipefail
    cwd: str | None = None  # None: not known
    remote: bool = False  # runs through ssh
    limits: str = ""  # timeout and flock before the program, outermost first, with flags: "timeout -k flock"
    stdin: str = ""  # heredoc body attached to this command (never included in .text)
    stdout_redirect: str = ""  # last stdout redirection target (> / >> / >| / &> / &>>), never included in .text

    @property
    def text(self) -> str:
        """argv joined for matching; an argument with spaces stays quoted."""
        return " ".join(shlex.quote(a) if re.search(r"\s", a) else a for a in self.argv)


def _close_paren(s: str, i: int) -> int:
    """Index of the `)` that closes a `$(` whose content starts at i."""
    depth = 1
    heredocs: list[re.Match[str]] = []
    while i < len(s):
        c = s[i]
        if s.startswith("<<<", i):
            i += 3
            continue
        if c == "<" and (m := HEREDOC_RE.match(s, i)):
            heredocs.append(m)
            i = m.end()
            continue
        if c == "\n" and heredocs:
            # Quotes and parentheses in a heredoc body are text: "Blender's" must not hide what follows.
            for m in heredocs:
                tabs = r"\t*" if m["tabs"] else ""
                end = re.compile(rf"\n{tabs}{re.escape(m['sq'] or m['dq'] or m['bare'])}(?=\n|$)").search(s, i)
                i = end.end() if end else i  # no end line: not a heredoc, for example `$((1<<n))`
            heredocs.clear()
            if s.startswith("\n", i):
                i += 1
            continue
        if c == "\\":
            i += 2
            continue
        if c == "'":
            j = s.find("'", i + 1)
            i = len(s) if j < 0 else j + 1
            continue
        if c == '"':
            i += 1
            while i < len(s) and s[i] != '"':
                if s[i] == "\\":
                    i += 1
                elif s.startswith("$(", i):
                    i = _close_paren(s, i + 2)
                i += 1
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return len(s)


def tokenize(s: str) -> tuple[list[tuple[str, str]], list[tuple[int, str]], list[str]]:
    """Return (tokens, command substitutions, heredoc bodies). Tokens are ('word', text), ('op', op), or ('heredoc', idx).

    A substitution is (index of the token it belongs to, text)."""
    tokens: list[tuple[str, str]] = []
    subs: list[tuple[int, str]] = []
    bodies: list[str] = []
    heredocs: list[tuple[int, str, bool]] = []
    word: list[str] | None = None
    drop_next = False  # the next word is a non-stdout redirection target
    want_stdout = False  # the next word is a stdout redirection target (> / >> / >| / &> / &>>)
    want_heredoc: bool | None = None  # next word is a heredoc delimiter (value: strip tabs)

    def end_word() -> None:
        nonlocal word, drop_next, want_stdout, want_heredoc
        if word is None:
            return
        text = "".join(word)
        word = None
        if want_heredoc is not None:
            idx = len(bodies)
            bodies.append("")
            heredocs.append((idx, text, want_heredoc))
            tokens.append(("heredoc", str(idx)))
            want_heredoc = None
        elif want_stdout:
            tokens.append(("stdout", text))
            want_stdout = False
        elif drop_next:
            drop_next = False
        else:
            tokens.append(("word", text))

    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == "\\" and i + 1 < n:
            if s[i + 1] != "\n":
                word = (word or []) + [s[i + 1]]
            i += 2
        elif c == "'":
            j = s.find("'", i + 1)
            j = n if j < 0 else j
            word = (word or []) + [s[i + 1:j]]
            i = j + 1
        elif c == '"':
            word = word or []
            i += 1
            while i < n and s[i] != '"':
                if s[i] == "\\" and i + 1 < n:
                    word.append(s[i + 1])
                    i += 2
                elif s.startswith("$(", i):
                    j = _close_paren(s, i + 2)
                    subs.append((len(tokens), s[i + 2:j]))
                    word.append("$()")
                    i = j + 1
                else:
                    word.append(s[i])
                    i += 1
            i += 1
        elif s.startswith("$(", i):
            j = _close_paren(s, i + 2)
            subs.append((len(tokens), s[i + 2:j]))
            word = (word or []) + ["$()"]
            i = j + 1
        elif c == "`":
            j = s.find("`", i + 1)
            j = n if j < 0 else j
            subs.append((len(tokens), s[i + 1:j]))
            word = (word or []) + ["$()"]
            i = j + 1
        elif c == "#" and word is None:
            j = s.find("\n", i)
            i = n if j < 0 else j
        elif c == "\n":
            end_word()
            tokens.append(("op", ";"))
            i += 1
            for idx, delim, strip_tabs in heredocs:
                lines: list[str] = []
                while i < n:
                    j = s.find("\n", i)
                    j = n if j < 0 else j
                    line = s[i:j]
                    i = j + 1
                    if (line.lstrip("\t") if strip_tabs else line) == delim:
                        break
                    lines.append(line)
                bodies[idx] = "\n".join(lines)
            heredocs.clear()
        elif c in " \t\r":
            end_word()
            i += 1
        elif c in "<>" or s.startswith("&>", i):
            fd = ""
            if word is not None and "".join(word).isdigit():
                fd = "".join(word)
                word = None  # file descriptor number
            end_word()
            m = re.compile(r"<<<|<<-?|&>>?|>>|>\||[<>]&(?:\d+|-)?|[<>]").match(s, i)
            op = m.group(0)
            i = m.end()
            if op in ("<<", "<<-"):
                want_heredoc = op == "<<-"
            elif not re.fullmatch(r"[<>]&(?:\d+|-)", op):
                if op in (">", ">>", ">|", "&>", "&>>") and fd in ("", "1"):
                    want_stdout = True
                else:
                    drop_next = True
        elif c in ";&|()":
            end_word()
            op = next((o for o in ("&&", "||", ";;", "|&") if s.startswith(o, i)), c)
            tokens.append(("op", "|" if op == "|&" else op))
            i += len(op)
        else:
            word = (word or []) + [c]
            i += 1
    end_word()
    return tokens, subs, bodies


def _strip_wrappers(argv: list[str], env: dict[str, str]) -> tuple[list[str], str]:
    """Remove `VAR=x`, env, timeout, nohup, flock … so argv[0] is the program that matters.

    Only shell-prefix assignments and assignments after `env` are valid environment variables;
    `VAR=x` placed directly after `flock`/`timeout`/etc. fails at runtime (execvp treats it as a
    command name), so it is not recorded in `env` even though we keep scanning to the real binary.
    """
    argv = list(argv)
    limits: list[str] = []
    allow_assign = True
    while argv:
        head = os.path.basename(argv[0])
        if head == "command" and len(argv) > 1 and re.fullmatch(r"-p?[vV]", argv[1]):
            break  # `command -v godot` looks the program up and does not run it
        if ASSIGN_RE.match(argv[0]):
            key, value = argv.pop(0).split("=", 1)
            if allow_assign:
                env[key.rstrip("+")] = value
        elif head == "env":
            argv.pop(0)
            while argv and argv[0].startswith("-"):
                flag = argv.pop(0)
                if flag in ("-u", "-C", "-S") and argv:
                    argv.pop(0)
            allow_assign = True
        elif head == "time":
            argv.pop(0)
            while argv and argv[0].startswith("-"):
                argv.pop(0)
        elif head in ("nohup", "setsid", "command", "exec", "stdbuf", "ionice", "nice"):
            argv.pop(0)
            while argv and argv[0].startswith("-"):
                flag = argv.pop(0)
                if flag in ("-n", "-u", "-c", "-i", "-o", "-e") and argv:
                    argv.pop(0)
            allow_assign = False
        elif head in ("timeout", "flock"):
            argv.pop(0)
            limits.append(head)
            while argv and argv[0].startswith("-"):
                flag = argv.pop(0)
                limits.append(flag)
                if flag in ("-k", "-s", "-w", "-E") and argv:
                    argv.pop(0)
            if argv:
                argv.pop(0)  # duration or lock file
            if head == "flock" and argv and argv[0] == "-c":
                argv = ["bash"] + argv
            allow_assign = False
        else:
            break
    return argv, " ".join(limits)


def _resolve_dir(path: str, cwd: str | None) -> str | None:
    path = os.path.expanduser(path)
    if path.startswith("$HOME"):
        path = os.path.expanduser("~") + path[5:]
    if "$" in path or "*" in path or path == "-":
        return None
    if os.path.isabs(path):
        return os.path.normpath(path)
    return os.path.normpath(os.path.join(cwd, path)) if cwd else None


def scan(command: str, cwd: str | None = None, _loop: bool = False, _remote: bool = False,
         _env: dict[str, str] | None = None, _depth: int = 0) -> list[Command]:
    """All simple commands in a command line, in order, including nested shells."""
    if _depth > MAX_DEPTH:
        return []
    tokens, subs, bodies = tokenize(command)
    exported = dict(_env or {})
    out: list[Command] = []
    pipeline: list[Command] = []
    loops: list[bool] = []
    pipefail = False
    profile_lib = False
    argv: list[str] = []
    heredoc_ids: list[int] = []
    stdout_targets: list[str] = []
    sub_loops: list[bool] = []  # for each entry of subs: does its command belong to a wait loop?

    def flush(op: str, end: int) -> None:
        nonlocal argv, cwd, pipefail, pipeline, profile_lib, heredoc_ids, stdout_targets
        words, argv = argv, []
        hids, heredoc_ids = heredoc_ids, []
        redirects, stdout_targets = stdout_targets, []
        while words and words[0] in KEYWORDS:
            kw = words.pop(0)
            if kw in ("while", "until"):
                loops.append(True)
            elif kw == "done" and loops:
                loops.pop()
        # `while [ -n "$(pgrep -f x)" ]` waits as well; `for p in $(ps ...)` lists once.
        in_loop = _loop or any(loops)
        while len(sub_loops) < len(subs) and subs[len(sub_loops)][0] <= end:
            sub_loops.append(in_loop)
        found: list[Command] = []
        if words and words[0] in ("for", "select", "case"):
            if words[0] != "case":
                loops.append(False)
        elif words:
            env = dict(exported)
            args, limits = _strip_wrappers(words, env)
            if not args:
                exported.update(env)
            else:
                name = os.path.basename(args[0])
                stdin = "\n".join(bodies[h] for h in hids if bodies[h])
                stdout_redirect = redirects[-1] if redirects else ""
                cmd = Command(args, env, in_loop, op == "|", False, cwd, _remote, limits, stdin, stdout_redirect)
                if name == "export":
                    for a in args[1:]:
                        if ASSIGN_RE.match(a):
                            key, value = a.split("=", 1)
                            exported[key] = value
                elif name == "cd":
                    cwd = _resolve_dir(args[1], cwd) if len(args) > 1 else os.path.expanduser("~")
                elif name == "set" and "pipefail" in args:
                    pipefail = "-o" in args or any(a.startswith("-") and a.endswith("o") for a in args)
                elif name in ("source", ".") and len(args) > 1 and os.path.basename(args[1]) == "godot_profile.sh":
                    profile_lib = True
                elif name == "isolate_godot_profile" and profile_lib and len(args) > 1 and not args[1].startswith("-"):
                    if not exported.get("XDG_DATA_HOME"):
                        exported["XDG_DATA_HOME"] = f"/tool-profile/{args[1]}"
                found.append(cmd)
                nested, remote = None, _remote
                if name in SHELLS:
                    flag = next((k for k, a in enumerate(args[1:], 1)
                                 if re.fullmatch(r"-[a-z]*c", a)), None)
                    if flag is not None and flag + 1 < len(args):
                        nested = args[flag + 1]
                elif name == "eval":
                    nested = " ".join(args[1:])
                elif name == "ssh":
                    k = 1
                    while k < len(args) and args[k].startswith("-"):
                        k += 2 if args[k] in ("-o", "-i", "-p", "-l", "-F", "-J", "-L", "-R") else 1
                    nested, remote = " ".join(args[k + 1:]), True
                if nested:
                    found += scan(nested, None if remote else cwd, in_loop, remote, env, _depth + 1)
        out.extend(found)
        pipeline.extend(found[:1])
        if op != "|":
            # `check | grep -q PASSED && next` tests the output on purpose.
            tests_output = bool(pipeline) and re.match(r"[ef]?grep .*-\w*q", pipeline[-1].text)
            if op == "&&" and len(pipeline) > 1 and not pipefail and not tests_output:
                for cmd in pipeline[:-1]:
                    cmd.pipe_then_chain = True
            pipeline = []

    for index, (kind, text) in enumerate(tokens):
        if kind == "word":
            argv.append(text)
        elif kind == "heredoc":
            heredoc_ids.append(int(text))
        elif kind == "stdout":
            stdout_targets.append(text)
        else:
            flush(text, index)
    flush(";", len(tokens))
    for (_, sub), waits in zip(subs, sub_loops, strict=True):
        out += scan(sub, cwd, waits, _remote, exported, _depth + 1)
    return out
