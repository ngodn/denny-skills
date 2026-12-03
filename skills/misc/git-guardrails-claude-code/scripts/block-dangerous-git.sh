#!/usr/bin/env bash
# Claude Code PreToolUse hook: block destructive git commands before execution.
#
# Reads hook JSON on stdin (`{"tool_input":{"command":"..."}}`).
# Exits 0 to allow, 2 to block (with a message on stderr).
#
# usage: echo '{"tool_input":{"command":"git push"}}' | block-dangerous-git.sh
#        block-dangerous-git.sh --help
set -u

case "${1:-}" in
  -h|--help)
    sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'
    exit 0
    ;;
esac

SCRIPT=$(cat <<'PY'
import json
import os
import re
import sys

GIT_VALUE_OPTS = {
    "-C", "-c", "--git-dir", "--work-tree", "--namespace",
    "--super-prefix", "--config-env", "--exec-path", "--list-cmds",
}
GIT_FLAG_OPTS = {
    "-p", "--paginate", "-P", "--no-pager", "--no-replace-objects",
    "--bare", "--literal-pathspecs", "--glob-pathspecs", "--noglob-pathspecs",
    "--icase-pathspecs", "--no-optional-locks", "--no-advice", "--no-lazy-fetch",
}
CHECKOUT_VALUE_OPTS = {"-b", "-B", "--orphan", "--conflict", "--pathspec-from-file"}
RESTORE_VALUE_OPTS = {"-s", "--source", "--conflict", "--pathspec-from-file"}
SHELL_NAMES = {"sh", "bash", "zsh", "dash", "ksh"}
WRAPPER_CMDS = {"command", "builtin", "exec", "nohup", "setsid", "time"}
ENV_VAR_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def parse_commands(text):
    """Split shell text into simple-command token lists, also extracting $(...) and `...`."""
    commands = []
    substitutions = []
    cur_cmd = []
    cur_tok = []
    in_tok = False
    i = 0
    n = len(text)

    def flush_tok():
        nonlocal in_tok
        if in_tok:
            cur_cmd.append("".join(cur_tok))
            cur_tok.clear()
            in_tok = False

    def flush_cmd():
        flush_tok()
        if cur_cmd:
            commands.append(list(cur_cmd))
            cur_cmd.clear()

    def read_dollar_paren(start):
        # start points right after "$("
        depth = 1
        j = start
        sq = dq = False
        while j < n and depth > 0:
            ch = text[j]
            if sq:
                if ch == "'":
                    sq = False
                j += 1
            elif dq:
                if ch == "\\" and j + 1 < n:
                    j += 2
                elif ch == '"':
                    dq = False
                    j += 1
                elif ch == "$" and j + 1 < n and text[j + 1] == "(":
                    depth += 1
                    j += 2
                else:
                    j += 1
            else:
                if ch == "\\" and j + 1 < n:
                    j += 2
                elif ch == "'":
                    sq = True
                    j += 1
                elif ch == '"':
                    dq = True
                    j += 1
                elif ch == "(":
                    depth += 1
                    j += 1
                elif ch == ")":
                    depth -= 1
                    j += 1
                else:
                    j += 1
        inner_end = j - 1 if depth == 0 else j
        substitutions.append(text[start:inner_end])
        return j

    def read_backtick(start):
        # start points right after "`"
        j = start
        buf = []
        while j < n:
            ch = text[j]
            if ch == "\\" and j + 1 < n:
                buf.append(text[j + 1])
                j += 2
            elif ch == "`":
                j += 1
                break
            else:
                buf.append(ch)
                j += 1
        substitutions.append("".join(buf))
        return j

    while i < n:
        ch = text[i]
        if ch == "\n":
            flush_cmd()
            i += 1
        elif ch in (" ", "\t", "\r"):
            flush_tok()
            i += 1
        elif ch == "#" and not in_tok:
            while i < n and text[i] != "\n":
                i += 1
        elif ch in (";", "|", "&", "(", ")"):
            flush_cmd()
            if ch in ("|", "&") and i + 1 < n and text[i + 1] == ch:
                i += 2
            else:
                i += 1
        elif ch == "'":
            in_tok = True
            i += 1
            while i < n and text[i] != "'":
                cur_tok.append(text[i])
                i += 1
            if i < n:
                i += 1
        elif ch == '"':
            in_tok = True
            i += 1
            while i < n and text[i] != '"':
                c = text[i]
                if c == "\\" and i + 1 < n:
                    nxt = text[i + 1]
                    if nxt in ('"', "\\", "$", "`", "\n"):
                        cur_tok.append(nxt)
                        i += 2
                    else:
                        cur_tok.append(c)
                        i += 1
                elif c == "$" and i + 1 < n and text[i + 1] == "(":
                    i = read_dollar_paren(i + 2)
                elif c == "`":
                    i = read_backtick(i + 1)
                else:
                    cur_tok.append(c)
                    i += 1
            if i < n:
                i += 1
        elif ch == "\\" and i + 1 < n:
            in_tok = True
            if text[i + 1] != "\n":
                cur_tok.append(text[i + 1])
            i += 2
        elif ch == "$" and i + 1 < n and text[i + 1] == "(":
            in_tok = True
            i = read_dollar_paren(i + 2)
        elif ch == "`":
            in_tok = True
            i = read_backtick(i + 1)
        else:
            in_tok = True
            cur_tok.append(ch)
            i += 1

    flush_cmd()
    for sub in substitutions:
        commands.extend(parse_commands(sub))
    return commands


def strip_wrappers(tokens):
    """Strip leading env assignments and wrapper commands (env, sudo, timeout, etc.)."""
    i = 0
    n = len(tokens)
    while i < n:
        tok = tokens[i]
        if ENV_VAR_RE.match(tok):
            i += 1
            continue
        base = os.path.basename(tok)
        if base in WRAPPER_CMDS:
            i += 1
            while i < n and tokens[i].startswith("-") and tokens[i] != "--":
                i += 1
            if i < n and tokens[i] == "--":
                i += 1
            continue
        if base == "env":
            i += 1
            while i < n:
                t = tokens[i]
                if t == "--":
                    i += 1
                    break
                if t in ("-u", "--unset", "-C", "--chdir", "-S", "--split-string"):
                    i += 2
                elif t.startswith("-"):
                    i += 1
                elif ENV_VAR_RE.match(t):
                    i += 1
                else:
                    break
            continue
        if base in ("sudo", "nice", "timeout"):
            i += 1
            while i < n and tokens[i].startswith("-"):
                t = tokens[i]
                if t == "--":
                    i += 1
                    break
                if t in ("-u", "-g", "-n", "-s", "-k", "--signal", "--kill-after", "-C"):
                    i += 2
                else:
                    i += 1
            if base == "timeout" and i < n:
                # timeout <duration> <cmd...>
                i += 1
            continue
        break
    return tokens[i:]


def is_dot_pathspec(tok):
    return tok in (".", "./")


def check_git_args(args):
    """Return a human-readable danger label if `git <args>` is destructive, else None."""
    i = 0
    n = len(args)
    while i < n:
        a = args[i]
        if a == "--":
            return None
        if a in GIT_VALUE_OPTS:
            i += 2
            continue
        if any(a.startswith(opt + "=") for opt in GIT_VALUE_OPTS if opt.startswith("--")):
            i += 1
            continue
        if (a.startswith("-C") or a.startswith("-c")) and len(a) > 2:
            i += 1
            continue
        if a in GIT_FLAG_OPTS or a.startswith("--exec-path="):
            i += 1
            continue
        if a.startswith("-"):
            i += 1
            continue
        break

    if i >= n:
        return None
    sub = args[i]
    rest = args[i + 1:]

    if sub == "push":
        return "git push"

    if sub == "reset":
        for a in rest:
            if a == "--":
                break
            if a == "--hard":
                return "git reset --hard"
        return None

    if sub == "clean":
        for a in rest:
            if a == "--":
                break
            if a == "--force" or (a.startswith("-") and not a.startswith("--") and "f" in a[1:]):
                return "git clean -f"
        return None

    if sub == "branch":
        has_delete = False
        has_force = False
        for a in rest:
            if a == "--":
                break
            if a == "--delete":
                has_delete = True
            elif a == "--force":
                has_force = True
            elif a.startswith("-") and not a.startswith("--"):
                flags = a[1:]
                if "D" in flags:
                    return "git branch -D"
                if "d" in flags:
                    has_delete = True
                if "f" in flags:
                    has_force = True
        if has_delete and has_force:
            return "git branch -D"
        return None

    if sub == "checkout":
        j = 0
        after_dd = False
        while j < len(rest):
            a = rest[j]
            if not after_dd:
                if a == "--":
                    after_dd = True
                    j += 1
                    continue
                if a in CHECKOUT_VALUE_OPTS:
                    j += 2
                    continue
                if a.startswith("-"):
                    j += 1
                    continue
            if is_dot_pathspec(a):
                return "git checkout ."
            j += 1
        return None

    if sub == "restore":
        j = 0
        after_dd = False
        while j < len(rest):
            a = rest[j]
            if not after_dd:
                if a == "--":
                    after_dd = True
                    j += 1
                    continue
                if a in RESTORE_VALUE_OPTS:
                    j += 2
                    continue
                if a.startswith("-"):
                    j += 1
                    continue
            if is_dot_pathspec(a):
                return "git restore ."
            j += 1
        return None

    return None


def inspect_text(command_text, depth=0):
    if depth > 4:
        return None
    for raw_tokens in parse_commands(command_text):
        tokens = strip_wrappers(raw_tokens)
        if not tokens:
            continue
        exe = os.path.basename(tokens[0])
        if exe == "git":
            hit = check_git_args(tokens[1:])
            if hit:
                return hit
        elif exe in SHELL_NAMES:
            # Inspect inline script passed to sh/bash -c / -lc / -ec
            j = 1
            while j < len(tokens):
                t = tokens[j]
                if t == "--":
                    break
                if t.startswith("-") and not t.startswith("--") and "c" in t[1:]:
                    if j + 1 < len(tokens):
                        hit = inspect_text(tokens[j + 1], depth + 1)
                        if hit:
                            return hit
                    break
                if not t.startswith("-"):
                    break
                j += 1
    return None


def main():
    raw = sys.stdin.read()
    if not raw.strip():
        return 0
    try:
        data = json.loads(raw)
    except ValueError:
        return 0
    command = ((data.get("tool_input") or {}).get("command")) if isinstance(data, dict) else None
    if not isinstance(command, str) or not command.strip():
        return 0
    hit = inspect_text(command)
    if hit:
        sys.stderr.write(
            f"BLOCKED: '{command}' matches dangerous pattern '{hit}'. "
            "The user has prevented you from doing this.\n"
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
PY
)
exec python3 -I -c "$SCRIPT"
