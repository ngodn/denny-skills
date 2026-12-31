#!/usr/bin/env python3
"""Stream a lane started by run_lane.sh as Monitor events, for any vendor (claude, codex, agy):
its messages, failed commands, a 10-minute heartbeat with the current step, a stall warning after
15 quiet minutes, and the exit.

Usage:
  watch_lane.py <run dir> [label] [--from-end]
"""
import json
import os
import re
import sys
sys.dont_write_bytecode = True
import time

READS = ('cat ', 'sed ', 'ls ', 'rg ', 'grep', 'find', 'head', 'tail', 'jq ', 'wc ')


class LaneWatcher:
    """Format vendor event-stream records into single-line Monitor events."""

    def __init__(self, vendor, label, emit=None):
        if vendor not in ('codex', 'claude', 'agy'):
            raise ValueError(f"watch_lane.py: unsupported vendor {vendor!r} (expected codex, claude, or agy)")
        self.vendor = vendor
        self.label = label.upper()
        self.current = ''
        self.agy_text = {}  # agy streams a reply in pieces per step
        self.refused = False  # a safety refusal was already reported from the assistant message
        self._emit = emit or (lambda line: print(line, flush=True))
        self._dispatch = {'codex': self.codex, 'claude': self.claude, 'agy': self.agy}[vendor]

    def say(self, text):
        self._emit(f'{self.label} ' + str(text)[:400].replace('\n', ' '))

    def failed(self, cmd, code):
        # A search or listing that matched nothing exits non-zero; that is noise, not a failure.
        if code in (0, None) or any(w in cmd.split('-lc', 1)[-1][:12] for w in READS):
            return
        self.say(f'command failed (exit {code}): {cmd[-160:]}')

    def codex(self, e):
        it = e.get('item', {})
        t = it.get('type')
        if t == 'command_execution':
            self.current = it.get('command', '')[-160:]
            if e.get('type') == 'item.completed':
                self.failed(self.current, it.get('exit_code'))
        elif t == 'agent_message' and e.get('type') == 'item.completed':
            self.say('says: ' + it.get('text', ''))
        elif e.get('type') in ('turn.failed', 'error'):
            self.say('ERROR: ' + json.dumps(e)[:300])

    def claude(self, e):
        t = e.get('type')
        if t == 'assistant':
            msg = e.get('message', {})
            if msg.get('stop_reason') == 'refusal':
                d = msg.get('stop_details') or {}
                self.refused = True
                self.say(f"REFUSED by Anthropic's safeguards (category {d.get('category') or 'unknown'}): "
                         'reroute this step, do not resume with a reworded brief')
            for c in msg.get('content', []):
                if c.get('type') == 'text' and c.get('text', '').strip():
                    self.say('says: ' + c['text'])
                elif c.get('type') == 'tool_use':
                    inp = c.get('input', {})
                    self.current = str(inp.get('command') or json.dumps(inp))[:160]
        elif t == 'user':
            for c in e.get('message', {}).get('content', []) or []:
                if isinstance(c, dict) and c.get('type') == 'tool_result' and c.get('is_error'):
                    self.failed(self.current, 'error')
        elif t == 'result':
            stops = e.get('safety_stops') or 0
            if not self.refused and (e.get('stop_reason') == 'refusal' or stops):
                self.say(f'REFUSED by safeguards ({stops or 1} safety stop(s) this turn): '
                         'reroute this step, do not resume with a reworded brief')
            if e.get('is_error'):
                self.say('ERROR: ' + str(e.get('result', ''))[:300])

    def agy(self, e):
        if e.get('event') == 'result':
            r = e.get('result', {})
            if r.get('status') != 'SUCCESS':
                self.say('ERROR: ' + json.dumps(r)[:300])
            return
        s = e.get('step_update') or {}
        if s.get('step_type') == 'tool':
            info = s.get('tool_info', {})
            params = info.get('parameters', {})
            self.current = str(params.get('CommandLine') or json.dumps(params))[:160]
            m = re.match(r'Command exited with code (\d+)', info.get('output', '') or '')
            if s.get('state') == 'DONE' and m:
                self.failed(self.current, int(m.group(1)))
        elif s.get('step_type') == 'agent_response':
            idx = s.get('step_index')
            self.agy_text[idx] = self.agy_text.get(idx, '') + (s.get('text_delta') or '')
            if s.get('state') == 'DONE' and self.agy_text.get(idx, '').strip():
                self.say('says: ' + self.agy_text.pop(idx))

    def handle(self, event):
        self._dispatch(event)

    def feed_lines(self, lines):
        handled = 0
        for line in lines:
            try:
                e = json.loads(line)
            except Exception:
                continue
            self.handle(e)
            handled += 1
        return handled


def parse_args(argv):
    from_end = False
    pos = []
    for a in argv:
        if a in ('-h', '--help'):
            print(__doc__.strip())
            sys.exit(0)
        elif a == '--from-end':
            from_end = True
        elif a.startswith('-'):
            sys.stderr.write(f"watch_lane.py: unknown option {a!r}\n")
            sys.stderr.write("Usage: watch_lane.py <run dir> [label] [--from-end]\n")
            sys.exit(2)
        else:
            pos.append(a)
    if not pos or len(pos) > 2:
        sys.stderr.write("Usage: watch_lane.py <run dir> [label] [--from-end]\n")
        sys.exit(2)
    run = pos[0]
    label = (pos[1] if len(pos) > 1 else os.path.basename(run.rstrip(os.sep)).rsplit('-', 2)[0]).upper()
    return run, label, from_end


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def retrying(run, patience=600):
    """True while run_lane.sh is between tries of an agy lane that hit a backend error."""
    path = os.path.join(run, 'stderr.log')
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            last = f.read().rstrip().rsplit('\n', 1)[-1]
        return last.startswith('run_lane: agy backend error') and time.time() - os.path.getmtime(path) < patience
    except OSError:
        return False


def main(argv=None):
    run, label, from_end = parse_args(sys.argv[1:] if argv is None else argv)
    ev, pidf, vf = (os.path.join(run, f) for f in ('events.jsonl', 'pid.txt', 'vendor.txt'))
    try:
        while not all(os.path.exists(f) for f in (ev, pidf, vf)):
            time.sleep(1)
        try:
            with open(pidf, encoding='utf-8') as f:
                pid = int(f.read().strip())
        except (OSError, ValueError) as exc:
            sys.stderr.write(f"watch_lane.py: invalid pid file {pidf}: {exc}\n")
            sys.exit(1)
        with open(vf, encoding='utf-8') as f:
            vendor = f.read().strip()
        try:
            watcher = LaneWatcher(vendor, label)
        except ValueError as exc:
            sys.stderr.write(f"{exc}\n")
            sys.exit(2)

        pos = os.path.getsize(ev) if from_end else 0
        last_event = last_beat = time.time()
        while True:
            with open(ev, encoding='utf-8', errors='replace') as f:
                f.seek(pos)
                lines = f.readlines()
                pos = f.tell()
            if watcher.feed_lines(lines):
                last_event = time.time()
            now = time.time()
            if now - last_beat > 600:
                watcher.say(f'heartbeat: running, current step: {watcher.current}')
                last_beat = now
            if now - last_event > 900:
                watcher.say('STALL: no events for 15 min')
                last_event = now
            if not alive(pid):
                time.sleep(2)
                xf = os.path.join(run, 'exit.txt')
                if not os.path.exists(xf) and retrying(run):
                    # run_lane.sh pauses, then resumes the agy conversation under a new pid.
                    try:
                        with open(pidf, encoding='utf-8') as f:
                            pid = int(f.read().strip())
                    except (OSError, ValueError):
                        pass
                    continue
                code = open(xf, encoding='utf-8').read().strip() if os.path.exists(xf) else '?'
                watcher.say(f'finished, exit {code}')
                break
            time.sleep(5)
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == '__main__':
    main()
