#!/usr/bin/env python3
"""Antigravity (agy) delivery bridge and long-lived stream-json inbox daemon.

Modes:
  1. Deliver unread mailbox messages to an agy session (daemon FIFO, interactive wakeup, or headless --conversation):
     agy_bridge.py deliver <target> [--model MODEL] [--timeout SEC]

  2. Manage a long-lived headless agy inbox (--input-format stream-json):
     agy_bridge.py daemon start <name> [--model MODEL] [--cwd DIR] [--conversation CID]
     agy_bridge.py daemon status <name>
     agy_bridge.py daemon stop <name>
"""
import glob
import json
import os
import re
import signal
import subprocess
import sys
sys.dont_write_bytecode = True
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
import latest_model  # noqa: E402
import list_peers  # noqa: E402
import mail  # noqa: E402

HOME = os.path.expanduser("~")
MAIL_PY = os.path.join(SCRIPT_DIR, "mail.py")

# Antigravity model ids as `agy models` lists them (agy 1.5.20). The effort is part of the id.
# Defaults when no effort is given: Neon high, Carbon medium, Hydrogen medium. We never go above high.
AGY_DEFAULT_MODEL = "gemini-4-neon-high"
AGY_BASES = {
    # base id: (label in cli.log, default effort, efforts agy accepts)
    "gemini-4-neon": ("gemini 4 neon", "high", ("low", "medium", "high")),
    "gemini-4-carbon": ("gemini 4 carbon", "medium", ("low", "medium", "high")),
    "gemini-4-hydrogen": ("gemini 4 hydrogen", "medium", ("low", "medium", "high")),
}
AGY_ALIASES = {
    "neon": "gemini-4-neon",
    "carbon": "gemini-4-carbon",
    "hydrogen": "gemini-4-hydrogen",
}
# Claude on agy has no version here: agy-opus and agy-sonnet are the newest `agy models` offers.
AGY_CLAUDE_EFFORT = {"opus": "high", "sonnet": "medium"}
# Orchestrator: a planner model hands steps to Hydrogen. Takes no effort.
AGY_ORCHESTRATORS = {
    "orchestrator": "gemini-pro-orchestrator-neon",
    "orch": "gemini-pro-orchestrator-neon",
    "orch-neon": "gemini-pro-orchestrator-neon",
    "orch-carbon": "gemini-pro-orchestrator",
    "orch-argon": "gemini-pro-orchestrator-argon",
}
# Gone from agy for Pro/Ultra accounts: (id prefix, what to use instead).
AGY_RETIRED = {
    "argon": ("gemini-4-argon", "orch-argon (Argon is only an Orchestrator planner now) or carbon"),
    "flash": ("gemini-3.8-flash", "hydrogen-low"),
    "gpt-oss": ("gpt-oss-120b", "hydrogen-low"),
}

MODEL_SHORT = dict(AGY_ORCHESTRATORS)
for _alias, _base in AGY_ALIASES.items():
    MODEL_SHORT[_alias] = f"{_base}-{AGY_BASES[_base][1]}"
    for _eff in AGY_BASES[_base][2]:
        MODEL_SHORT[f"{_alias}-{_eff}"] = f"{_base}-{_eff}"


def _retired(m):
    for short, (prefix, instead) in AGY_RETIRED.items():
        if m == short or m.startswith(short + "-") or m.startswith(prefix):
            return instead
    return None


def _claude_on_agy(m, strict):
    """agy-opus[-effort], claude-opus-5-5[-effort] or "Claude Opus 5.5 (High)" -> an agy id, else None."""
    low = m.lower()
    short = re.fullmatch(r"agy-(opus|sonnet)(?:-(low|medium|high))?", low)
    full = re.match(r"claude[- ](opus|sonnet)[- ](\d+(?:[-.]\d+)?)(?:-(low|medium|high)$| \((low|medium|high)\)|$)", low)
    if not short and not full:
        return None
    family = (short or full).group(1)
    effort = (short.group(2) if short else full.group(3) or full.group(4)) or AGY_CLAUDE_EFFORT[family]
    if full and strict:  # an exact version somebody asked for
        return f"claude-{family}-{full.group(2).replace('.', '-')}-{effort}"
    base = latest_model.latest(family, "agy")
    if not base:
        if full:
            return f"claude-{family}-{full.group(2).replace('.', '-')}-{effort}"
        raise SystemExit(f"agy_bridge: `agy models` lists no Claude {family}")
    return f"{base}-{effort}"


def normalize_agy_model(m, strict=True):
    """Short name, id or cli.log label -> an id `agy --model` takes.

    strict=False (resuming a conversation) moves a Claude model to its newest
    version, and falls back to the default for a model agy has since dropped
    instead of exiting.
    """
    if not m or m == "unknown":
        return AGY_DEFAULT_MODEL
    if m in MODEL_SHORT:
        return MODEL_SHORT[m]
    if m in AGY_ORCHESTRATORS.values():
        return m
    claude = _claude_on_agy(m, strict)
    if claude:
        return claude
    hint = _retired(m)
    if hint:
        if not strict:
            print(f"agy_bridge: {m} is gone from agy, using {AGY_DEFAULT_MODEL}", file=sys.stderr)
            return AGY_DEFAULT_MODEL
        raise SystemExit(f"agy_bridge: model {m!r} is not offered by agy any more; use {hint}")
    low = m.lower()
    if low.startswith("orchestrator"):  # "Orchestrator (Neon)" from cli.log
        for name, mid in (("neon", "gemini-pro-orchestrator-neon"), ("argon", "gemini-pro-orchestrator-argon")):
            if name in low:
                return mid
        return "gemini-pro-orchestrator"
    # Map a bare base id or a human label from cli.log back to a model id
    for base, (label, default, efforts) in AGY_BASES.items():
        if label in low or m == base:
            for eff in sorted(efforts, key=len, reverse=True):
                if f"({eff})" in low:
                    return f"{base}-{eff}"
            return f"{base}-{default}"
    return m


def with_effort(model, effort):
    """Swap the effort in a suffixed agy id. Orchestrators take none; unsupported levels exit."""
    if not effort or model in AGY_ORCHESTRATORS.values():
        return model
    base = re.sub(r"-(low|medium|high|xhigh)$", "", model)
    efforts = AGY_BASES.get(base, (None, None, ("low", "medium", "high")))[2]
    if effort not in efforts:
        raise SystemExit(f"agy_bridge: {base} takes effort {', '.join(efforts)}, not {effort}")
    return f"{base}-{effort}"


def find_live_lock_holder(cid):
    for pdir in glob.glob("/proc/[0-9]*"):
        try:
            pid = int(os.path.basename(pdir))
            for fd in os.listdir(f"{pdir}/fd"):
                t = os.readlink(f"{pdir}/fd/{fd}")
                if t.endswith(f"/presence/{cid}.lock"):
                    return pid, os.path.dirname(os.path.dirname(t))
        except Exception:
            continue
    return None, None


def count_results(events_path):
    if not os.path.exists(events_path):
        return 0, None
    cnt = 0
    last = None
    with open(events_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"event":"result"' in line:
                try:
                    obj = json.loads(line)
                    if obj.get("event") == "result":
                        cnt += 1
                        last = obj.get("result")
                except Exception:
                    pass
    return cnt, last


def format_delivery_prompt(messages):
    lines = []
    for h, b in messages:
        frm = h.get("from") or {}
        sender = f"{frm.get('harness', 'agent')}:{frm.get('id', 'unknown')}"
        model = frm.get("model", "unknown")
        mid = h.get("id", "")
        rep = f" (reply_to={h.get('reply_to')})" if h.get("reply_to") else ""
        lines.append(
            f"[Incoming Mail id={mid} from={sender} model={model}{rep}]\n"
            f"{b}\n"
            f"To reply to sender, run: python3 {MAIL_PY} send {sender} --reply-to {mid} \"<your reply>\"\n"
        )
    return "\n".join(lines)


def cmd_deliver(args):
    if any(a in ("-h", "--help") for a in args):
        print(__doc__.strip())
        sys.exit(0)
    model_override = None
    timeout = 90.0
    pos = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--model":
            if i + 1 >= len(args):
                sys.stderr.write("agy_bridge.py deliver: --model requires a value\n")
                sys.exit(2)
            model_override = args[i + 1]; i += 2
        elif a == "--timeout":
            if i + 1 >= len(args):
                sys.stderr.write("agy_bridge.py deliver: --timeout requires seconds\n")
                sys.exit(2)
            try:
                timeout = float(args[i + 1])
            except ValueError:
                sys.stderr.write(f"agy_bridge.py deliver: --timeout expects a number, got {args[i + 1]!r}\n")
                sys.exit(2)
            i += 2
        elif a.startswith("-"):
            sys.stderr.write(f"agy_bridge.py deliver: unknown option {a!r}\n")
            sys.stderr.write("Usage: agy_bridge.py deliver <target> [--model MODEL] [--timeout SEC]\n")
            sys.exit(2)
        else:
            pos.append(a); i += 1

    if not pos:
        sys.stderr.write("Usage: agy_bridge.py deliver <target> [--model MODEL] [--timeout SEC]\n")
        sys.exit(2)

    box, _, target_sid, _ = mail.resolve_recipient(pos[0])
    box_dir = os.path.join(mail.MAILBOX_ROOT, box)
    daemon_meta_path = os.path.join(box_dir, "daemon.json")

    # 1. Check if a stream-json daemon is active for this mailbox
    if os.path.exists(daemon_meta_path):
        try:
            dmeta = json.load(open(daemon_meta_path))
            dpid = dmeta.get("pid")
            if dpid and list_peers.proc_alive(dpid):
                files = mail.list_unread_files(box)
                if not files:
                    print(json.dumps({"mode": "stream-json-daemon", "note": "no unread messages"}))
                    return
                msgs = []
                for f in files:
                    msgs.append(mail.parse_message_file(f))
                    mail.mark_read(f)
                prompt = format_delivery_prompt(msgs)
                events_path = dmeta["events_path"]
                feed_path = dmeta["feed_path"]
                before_cnt, _ = count_results(events_path)
                payload = {"event": "user", "message": {"content": prompt}}
                with open(feed_path, "a", encoding="utf-8") as ff:
                    ff.write(json.dumps(payload, ensure_ascii=False) + "\n")
                    ff.flush()
                t0 = time.time()
                while time.time() - t0 < timeout:
                    now_cnt, last_res = count_results(events_path)
                    if now_cnt > before_cnt:
                        print(json.dumps({
                            "mode": "stream-json-daemon",
                            "conversation_id": dmeta.get("conversation_id"),
                            "model": dmeta.get("model"),
                            "result": last_res,
                        }))
                        return
                    time.sleep(0.5)
                print(json.dumps({"mode": "stream-json-daemon", "error": "timeout waiting for turn result"}))
                sys.exit(1)
        except Exception as e:
            sys.stderr.write(f"daemon delivery check error: {e}\n")

    # 2. Check if target_sid has a live interactive lock holder
    pid, app_dir = find_live_lock_holder(target_sid)
    if pid:
        # Leave unread in mailbox so the interactive session's `mail.py watch --once` wakes it
        print(json.dumps({
            "mode": "interactive-mailbox-wakeup",
            "conversation_id": target_sid,
            "pid": pid,
            "mailbox": box,
            "note": "left unread in mailbox for live session wakeup",
        }))
        return

    # 3. Idle conversation on disk: resume headlessly with `agy -p --conversation <cid>`
    files = mail.list_unread_files(box)
    if not files:
        print(json.dumps({"mode": "headless-resume", "note": "no unread messages"}))
        return
    # Pick the model before marking anything read, so a bad --model loses no mail.
    app_dir = os.path.join(HOME, ".gemini", "antigravity-cli")
    model = (normalize_agy_model(model_override) if model_override
             else normalize_agy_model(list_peers.agy_model_for_conv(app_dir, target_sid), strict=False))
    msgs = []
    for f in files:
        msgs.append(mail.parse_message_file(f))
        mail.mark_read(f)
    prompt = format_delivery_prompt(msgs)

    _, cwd, _, _ = list_peers.agy_summary_for_conv(app_dir, target_sid)
    run_cwd = cwd if (cwd and os.path.isdir(cwd)) else HOME

    cmd = [
        "agy", "-p", prompt,
        "--model", model,
        "--dangerously-skip-permissions",
        "--output-format", "json",
        "--add-dir", run_cwd,
        "--add-dir", SCRIPT_DIR,
        "--add-dir", mail.MAILBOX_ROOT,
    ]
    if re.match(r"^[0-9a-f]{8}-[0-9a-f]{4}-", target_sid):
        conv_db = os.path.join(app_dir, "conversations", f"{target_sid}.db")
        if os.path.exists(conv_db):
            cmd += ["--conversation", target_sid]

    res = subprocess.run(cmd, cwd=run_cwd, capture_output=True, text=True, timeout=timeout)
    try:
        out_json = json.loads(res.stdout)
    except Exception:
        out_json = {"raw_stdout": res.stdout[:500], "raw_stderr": res.stderr[:500]}
    print(json.dumps({
        "mode": "headless-resume",
        "conversation_id": out_json.get("conversation_id", target_sid),
        "model": model,
        "exit": res.returncode,
        "response": out_json.get("response", "").strip(),
    }))


def cmd_daemon(args):
    if any(a in ("-h", "--help") for a in args):
        print(__doc__.strip())
        sys.exit(0)
    if len(args) < 2:
        sys.stderr.write("Usage: agy_bridge.py daemon <start|status|stop> <name> [options]\n")
        sys.exit(2)
    action = args[0]
    if action not in ("start", "status", "stop"):
        sys.stderr.write(f"Unknown daemon action: {action}\n")
        sys.stderr.write("Usage: agy_bridge.py daemon <start|status|stop> <name> [options]\n")
        sys.exit(2)
    rest_all = args[1:]
    name_raw = None
    rest = []
    i = 0
    while i < len(rest_all):
        a = rest_all[i]
        if a in ("--id", "--name"):
            if i + 1 >= len(rest_all):
                sys.stderr.write(f"agy_bridge.py daemon: {a} requires a value\n")
                sys.exit(2)
            name_raw = rest_all[i + 1]; i += 2
        elif name_raw is None and not a.startswith("-"):
            name_raw = a; i += 1
        else:
            rest.append(a); i += 1
    if not name_raw:
        sys.stderr.write("Usage: agy_bridge.py daemon <start|status|stop> <name> [options]\n")
        sys.exit(2)
    name = mail.sanitize_box(name_raw)
    box_dir = os.path.join(mail.MAILBOX_ROOT, name)
    meta_path = os.path.join(box_dir, "daemon.json")

    if action == "status":
        if not os.path.exists(meta_path):
            print(json.dumps({"name": name, "status": "stopped"}))
            return
        d = json.load(open(meta_path))
        alive = list_peers.proc_alive(d.get("pid", -1))
        d["status"] = "running" if alive else "stopped"
        print(json.dumps(d, indent=2))
        return

    if action == "stop":
        if not os.path.exists(meta_path):
            print(json.dumps({"name": name, "status": "already_stopped"}))
            return
        d = json.load(open(meta_path))
        for k in ("tail_pid", "pid"):
            p = d.get(k)
            if p and list_peers.proc_alive(p):
                try:
                    os.kill(p, signal.SIGTERM)
                except OSError:
                    pass
        print(json.dumps({"name": name, "status": "stopped", "conversation_id": d.get("conversation_id")}))
        return

    if action == "start":
        model = AGY_DEFAULT_MODEL
        effort_override = None
        cwd = os.getcwd()
        conv_id = None
        i = 0
        while i < len(rest):
            a = rest[i]
            if a in ("--model", "--effort", "--cwd", "--conversation"):
                if i + 1 >= len(rest):
                    sys.stderr.write(f"agy_bridge.py daemon start: {a} requires a value\n")
                    sys.exit(2)
                if a == "--model":
                    model = normalize_agy_model(rest[i + 1])
                elif a == "--effort":
                    effort_override = rest[i + 1]
                elif a == "--cwd":
                    cwd = os.path.abspath(rest[i + 1])
                elif a == "--conversation":
                    conv_id = rest[i + 1]
                i += 2
            else:
                sys.stderr.write(f"agy_bridge.py daemon start: unknown argument {a!r}\n")
                sys.exit(2)
        model = with_effort(model, effort_override)

        os.makedirs(box_dir, exist_ok=True)
        # Ensure the shared OAuth token is fresh via the ~/.local/bin/agy lock wrapper
        # before starting the long-lived daemon (which must not hold invocation.lock for hours).
        subprocess.run(
            ["agy", "-p", "/usage", "--output-format", "json"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=20,
        )
        feed_path = os.path.join(box_dir, "feed.jsonl")
        events_path = os.path.join(box_dir, "events.jsonl")
        stderr_path = os.path.join(box_dir, "stderr.log")
        open(feed_path, "w").close()
        open(events_path, "w").close()

        tail_proc = subprocess.Popen(
            ["tail", "-f", "-n", "+1", feed_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        agy_cmd = [
            "agy", "-p=",
            "--input-format", "stream-json",
            "--output-format", "stream-json",
            "--model", model,
            "--dangerously-skip-permissions",
            "--add-dir", cwd,
            "--add-dir", SCRIPT_DIR,
            "--add-dir", mail.MAILBOX_ROOT,
        ]
        if conv_id:
            agy_cmd += ["--conversation", conv_id]

        ev_out = open(events_path, "a", encoding="utf-8")
        err_out = open(stderr_path, "a", encoding="utf-8")
        try:
            agy_proc = subprocess.Popen(
                agy_cmd,
                cwd=cwd,
                stdin=tail_proc.stdout,
                stdout=ev_out,
                stderr=err_out,
                start_new_session=True,
            )
        except Exception:
            tail_proc.terminate()
            raise
        finally:
            tail_proc.stdout.close()
            ev_out.close()
            err_out.close()

        cid = conv_id
        for _ in range(40):
            if os.path.exists(events_path):
                with open(events_path, "r", encoding="utf-8", errors="replace") as f:
                    for line in f:
                        if '"event":"init"' in line:
                            try:
                                cid = json.loads(line).get("conversation_id") or cid
                            except Exception:
                                pass
            if cid:
                break
            time.sleep(0.25)

        meta = {
            "name": name,
            "harness": "agy",
            "model": model,
            "cwd": cwd,
            "pid": agy_proc.pid,
            "tail_pid": tail_proc.pid,
            "conversation_id": cid or "",
            "feed_path": feed_path,
            "events_path": events_path,
            "stderr_path": stderr_path,
        }
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2)

        # Also link ~/.agent-mailbox/<cid> -> box_dir so addressing by conversation_id works
        if cid and cid != name:
            cid_link = os.path.join(mail.MAILBOX_ROOT, cid)
            if not os.path.exists(cid_link):
                try:
                    os.symlink(box_dir, cid_link)
                except OSError:
                    pass

        print(json.dumps(meta))
        return

    sys.stderr.write(f"Unknown daemon action: {action}\n")
    sys.exit(2)


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        print(__doc__.strip())
        sys.exit(0)
    sub = sys.argv[1]
    rest = sys.argv[2:]
    if sub == "deliver":
        cmd_deliver(rest)
    elif sub == "daemon":
        cmd_daemon(rest)
    else:
        sys.stderr.write(f"Unknown subcommand: {sub}\n")
        sys.exit(2)


if __name__ == "__main__":
    main()
