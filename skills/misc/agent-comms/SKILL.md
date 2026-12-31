---
name: agent-comms
description: "Talk to other agents on this machine or on the user's other machines: Claude Code sessions, Codex sessions and exec lanes, and Antigravity (agy, Google's agent CLI, which runs Gemini and Claude models). Use when messaging or answering a peer session, reporting on what other sessions are doing, launching or correcting a lane from another vendor, letting a non-Claude agent reach a Claude session, reaching an agent or starting a lane on another machine (home PC, laptop) over Tailscale, or settling who owns a shared resource (a game, an editor, the GPU)."
---

# Agent comms

Agents here share one machine and one user. **Talk to peers before you assume.** Most coordination failures are one session guessing what another is doing: a running game taken for the user playing, an editor taken for free, a decision re-asked.

Every launch runs without approval prompts, since a headless agent cannot answer one, and names its model and effort:

| Agent | Headless run | No-prompt flag | Model | Effort | Continue a session |
| --- | --- | --- | --- | --- | --- |
| Claude Code | `claude -p` (prompt on stdin) | `--dangerously-skip-permissions` | `--model "$(latest_model.py opus)"`, or `sonnet`, `haiku`, `fable` the same way (see "Claude versions") | `--effort low\|medium\|high` | `--resume <session-id>` |
| Codex | `codex exec -` (prompt on stdin) | `--dangerously-bypass-approvals-and-sandbox` | `-m gpt-6.2-sol` (Codex's default), `gpt-6.2-astra`, `gpt-6-luna` | `-c model_reasoning_effort=low\|medium\|high` | `codex exec resume <thread-id> "<msg>"` |
| Antigravity | `agy -p "<prompt>"` | `--dangerously-skip-permissions` | `--model gemini-4-neon-high` (default), `gemini-4-carbon-medium`, `gemini-helium-medium`, `gemini-4-hydrogen-medium`, `$(latest_model.py --agy opus)-high`, `$(latest_model.py --agy sonnet)-medium`, `gemini-pro-orchestrator-neon` | in the model id (or `--effort low\|medium\|high` with a base id) | `--conversation <id>` (or `-r`) |

**Google means `agy`.** "Gemini" is a family of models, not a harness: there is no `gemini` command to run. Google retired the old Gemini CLI for individual accounts and Antigravity (`agy`) replaced it, with both Gemini and Claude models inside. When the user or a brief says "gemini", start an `agy` lane. `~/.gemini/` is agy's own folder (login, conversations, settings, skills), so never clean it up as a leftover, and never install `gemini-cli` to fix something.

**Harness versus model:** the harness decides the tools, the address, the inbox and the quota bucket; the model decides how well it thinks. Claude Opus or Sonnet (`claude-*`) running inside `agy` is an `agy` agent with `agy`'s tools and an `agy` conversation id, not Claude Code's `SendMessage` or `Monitor`. It draws on Antigravity's `Claude and GPT models` quota (`3p-weekly`, `3p-5h`), never on the user's Claude Code limit. Address every agent by `harness:id` and treat the model as metadata.

Give `claude -p` its prompt on stdin: `--add-dir` takes several folders and swallows a trailing prompt argument, and with stdin left open it waits 3 s for input. In `agy`, do not pass both a suffixed model id and a differing `--effort` flag (`agy` exits 1 on a conflict). Never go above `high` on any vendor (agy offers `xhigh` on Neon, Helium and Hydrogen, Claude Code offers `xhigh` and `max`, Codex `xhigh`, `max` and `ultra`; we don't use them). When a lane needs more than `high` gives, move it up one model instead ("When a model changes" has the numbers). Orchestrator takes no effort at all. `agy models` prints the current ids. Argon (alone and as Orchestrator planner), Gemini 3.8 Flash and `gpt-oss-120b` are gone; `run_lane.sh` and `agy_bridge.py` refuse them with the replacement.

**Claude versions: always the newest, never pinned** (owner, 2026-12-23). Write the family name (`opus`, `sonnet`, `haiku`, `fable`; `agy-opus`, `agy-sonnet` on agy) in commands, briefs and notes. `scripts/latest_model.py <family>` prints the newest id from Anthropic's models page, and with `--agy` the newest one agy offers, which can be a version behind. `run_lane.sh`, `agy_bridge.py` and `mail.py` call it themselves, and a resumed lane moves to the newest version too. Do not pass a bare `--model opus` to `claude`: the CLI's aliases lag a release (2.1.357 still ran 5.5 after 5.6 was out). Give a full id only when the user asks for that exact version.

## List peers and quotas (all harnesses)

`scripts/list_peers.py [--quota] [--recent N] [--json]` lists every live session across Claude Code (`~/.claude/sessions/*.json`), Codex (`~/.codex/sessions/`), and Antigravity (`~/.gemini/antigravity*/presence/*.lock` plus `conversation_summaries.db`) with its harness, status (`busy`, `idle`, `waiting`), PID, model, id/address, title and `cwd`.

Claude sessions can run on different Claude accounts through claude-profiles (`ccp status`, repo `~/development/claude-profiles`). Each Claude peer in `list_peers.py` carries an `account` field, `--quota` adds a `claude:<account>` entry per extra account, and transcripts of a non-primary account live under its folder (`~/.claude-profiles/<name>/projects/`) unless the folder is shared.

With `--quota`, it also reads remaining quota per harness so a coordinator can route by budget:

- **Antigravity (`agy`):** `agy -p /usage --output-format json` (zero model tokens; reports `gemini-weekly`, `gemini-5h` shared by every Gemini 4 model and Orchestrator, and `3p-weekly`, `3p-5h` for Claude on agy). Quota is spent in proportion to token cost, so Helium and Hydrogen last longest and Carbon runs out fastest.
- **Codex (`codex`):** latest `rate_limits.primary` in `~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl`.
- **Claude Code (`claude`):** `cachedUsageUtilization.utilization` in `~/.claude.json` (`five_hour`, `seven_day`).

### Picking an Antigravity model

All of them draw on the same `gemini-weekly` and `gemini-5h` buckets. Facts from Google's model cards and pricing page, the Neon safety report (24 Nov 2026) and Artificial Analysis (31 Dec 2026, agy 1.6.7). AA index numbers here and in the two tables below are all version 5.1.1, one scale; older notes with other numbers used an earlier scale and do not compare.

| Model (`run_lane.sh` name) | Default effort | Good at | Watch out |
| --- | --- | --- | --- |
| Gemini 4 Neon (`neon`) | `high` | The everyday default. Repo-level edits, debugging, refactoring, grounded analysis, STEM. AA index 51 at `medium`, 57 at `high`, about 116 tokens/s, $3/$15 per MTok. Fewer unrequested actions and fewer monitor alerts than Carbon in Google's own tests, so the best Gemini for an unattended lane. Better than Carbon at finding vulnerabilities and writing secure code. | Falls off at `low` (39): use Helium at `medium` or `high` for cheap work instead. `xhigh` adds 2 points and takes 1.7 times as long; stay at `high`. Offensive security work (exploit writing, attack chains, recon against a target) is stopped by Google's deployed safeguards, usually early; see "Security work" below. |
| Gemini 4 Carbon (`carbon`) | `medium` (`high` for the hardest) | The largest model. The longest engineering jobs and hard multi-step knowledge work that Neon did not finish. AA index 50 / 53 / 55 at `low` / `medium` / `high`. | About 70 tokens/s and twice Neon's time per task (32 against 15 minutes at `high`), $4/$20 per MTok. Not a step up from Neon in general: pick it only after Neon failed on the same task. |
| Gemini Helium (`helium`) | `medium` | The small-model default (released 18 Dec 2026): mechanical edits, running and fixing tests, scripted chores, summaries, polling, relays. Hydrogen's price ($1.50/$7.50), a higher AA index at every effort (25 / 40 / 50 at `low` / `medium` / `high`) and about 206 tokens/s. | Weaker judgment on open-ended design. `low` only for relays and polling. Our own check was one coding task with 186 hidden tests: Helium, Hydrogen and Neon at `medium` all passed every one, in 72, 60 and 156 s, so it shows no difference in quality either way. |
| Gemini 4 Hydrogen (`hydrogen`) | `medium` | The previous small model, still offered and still what Orchestrator hands its steps to. AA index 22 / 36 / 47. | Same price as Helium and lower scores; keep it for lanes already running on it. |
| Orchestrator (`orch`, `orch-carbon`) | none | Neon (or Carbon) plans and hands steps to Hydrogen in one session, returning to the planner when Hydrogen gets stuck. Big jobs with many routine steps. | No effort control. Same model on both sides runs as a single agent. |

### Picking a Claude model

All four share the Claude account's five-hour and weekly limits, which drain roughly in step with price. The names mean the newest version of each family; prices, context (1M each), scores and speeds are for Fable 5.2, Opus 5.6, Sonnet 5.6 and Haiku 5.5 (Anthropic's models page and Artificial Analysis v5.1.1, 31 Dec 2026). The quirks come from the system cards of Fable 5.2, Opus 5.5, Sonnet 5.5 and Haiku 5.5, so for Opus and Sonnet they are a starting guess. Use effort `low`, `medium` or `high`, never above.

| Family (`run_lane.sh` name) | Price per MTok in/out | AA index at `medium` / `high` | Good at | Effort | Watch out |
| --- | --- | --- | --- | --- | --- |
| Fable (`fable`) | $8 / $40 | 54 / 58 | Long-horizon agent work that Opus did not finish. About 108 tokens/s. | `high`. | Twice Opus's price and, since Opus 5.6, a lower index at the same effort: Fable at `high` (58) sits below Opus at `low` (59). Single turns can run many minutes. Stops early: its card has it leaving doable, requested work undone in 6 to 13 percent of sessions. Briefs written for older models are often too prescriptive and make it worse; give the goal and the constraints, not step lists. |
| Opus (`opus`) | $4 / $20 | 59 / 61 | The default: lead sessions, architecture, reviews, judgment calls, hard coding. The highest index of any model here. About 120 tokens/s. | `high` for leads and hard work, `medium` or `low` for routine lanes (59 at both). Its default is `medium`, so name the effort. | Thinking cannot be turned off; lower the effort instead. Follows an instruction hidden in text the user pastes about 2 percent of the time. |
| Sonnet (`sonnet`) | $2 / $10 | 49 / 54 | Fast (about 156 tokens/s) everyday coding and multi-step agent lanes where the work is well specified. | `medium` for agentic coding and tool use, `low` (46) for chat-like work. | Half of Opus's price per token, but Opus at `low` outscores Sonnet at `high`, so compare the cost of a whole task before choosing it. Adds tests, docs and small files nobody asked for; say in the brief what it may create. |
| Haiku (`haiku`) | $0.10 / $0.50, $0.50 / $2.50 once a prompt passes 100K tokens | 22 / 26 | Cheap, fast (over 200 tokens/s) reading, summaries, classification, relays. | `low` or `medium` (its default). | At `low` it may skip a search or a check and stop early. A long session crosses 100K and costs five times as much, so `lane_handoff.sh` restarts Haiku lanes fresh at 90K. A refusal simply ends the request. |

### Picking a Codex model

**Check the plan first:** `codex debug models` lists what this account may run. On an account without a paid plan it shows only Luna models, and `codex exec` on Sol or Astra fails with "not supported when using Codex with a ChatGPT account"; use `agy` or `claude` then.

All share the Codex plan's five-hour and weekly windows. Facts from OpenAI's GPT-6.2 system card, model and pricing pages and the Codex release notes (codex-cli 0.180), and Artificial Analysis v5.1.1:

| Model (`run_lane.sh` name) | Price per MTok in/out | AA index at `medium` / `high` | Good at | Watch out |
| --- | --- | --- | --- | --- |
| GPT-6.2 Sol (`sol`) | $2 / $10 | 48 / 51 | Routine and heavy code and build lanes; about 77 tokens/s; a quarter of Astra's Codex credits per token (Plus: 17 to 180 messages per five hours). | More lazy and instruction-following slips in OpenAI's Codex replays than GPT-6.1 Sol (5.25 against 3.32 percent flagged lazy). |
| GPT-6.2 Astra (`astra`) | $8 / $40 | not checked on v5.1.1 | The deepest GPT-6.2 model, for the hardest long code jobs. | Slow (about 38 tokens/s) and four times Sol's credits. Left a blocker out of its report in 22 percent of OpenAI's trials, twice GPT-6 Astra's rate. |
| GPT-6 Luna (`luna`) | $0.10 / $0.50 | not checked on v5.1.1 | Cheap Codex relays, summaries and lookups (Plus: 350 to 3,000 messages per five hours). | Small model; not for judgment or debugging. |

GPT-6.3 Astra is the default for new chats on eligible plans since codex-cli 0.178 (AA index 54 at `medium`, 58 at `high`, about 53 tokens/s). It has had no check of ours, so `astra` still means 6.2; pass the full id to try it. Since 0.178 `codex exec resume` keeps the thread's saved model and effort unless told otherwise, and `run_lane.sh` always tells it.

Both GPT-6.2 models are rated Critical for cyber. They refuse more dual-use security work than GPT-6 did, a misuse monitor can block a response, and a misalignment monitor can pause or end a conversation for good ("some conversations ... cannot be resumed"). A Codex lane that dies without a clear error may have been stopped that way: read its last events before resuming it, and do not resume it in a loop.

### Routing by job

| Job | Harness | Model | Effort | Reason |
| --- | --- | --- | --- | --- |
| Lead session (the one the user talks to) | `claude` | `opus` | `high` | Highest index of any model here, on the user's own account. |
| Long autonomous job that Opus did not finish | `claude` | `fable` | `high` | A different model's second try, not a stronger one by the index; costs twice Opus, so one lane at a time. |
| Routine Claude lane, multi-step coding | `claude` | `opus`, or `sonnet` for well-specified work | `low` or `medium` | Opus at `low` outscores Sonnet at `high`; Sonnet is half the price per token. Compare cost per task on one real lane before putting a fleet on Sonnet. |
| Cheap Claude reading or summary lane | `claude` | `haiku` | `low` | A fraction of a percent of Opus's cost. |
| Lead coordination, architecture, hard judgment | `agy` | `gemini-4-neon` (`neon`) or Claude Opus (`agy-opus`) | `high` | Strong rule-following and triage on Antigravity's own quota (zero Claude Code spend). |
| Hardest long-horizon task that Neon did not finish | `agy` | `gemini-4-carbon` (`carbon`) | `high` | Largest Gemini; costs the most quota, so only when Neon is not enough. |
| Defensive security: audit code for vulnerabilities, review a patch, triage logs | `agy` | `gemini-4-neon` (`neon`) | `high` | Ahead of Carbon and of Opus 5.5 on Google's own security benchmarks, at half Carbon's tokens. |
| Offensive security on an authorized target (exploit, CTF, reverse engineering for an attack) | lead | none | none | Every vendor's safeguards now stop this work; see "Security work". |
| Routine lane work, multi-step coding, reviews | `agy` or `codex` | `gemini-4-neon` at `medium`, Claude Sonnet (`agy-sonnet`), or `gpt-6.2-sol` (`sol`) | `medium` or `high` | Fast, accurate work spread over separate quotas (`gemini-weekly`, `3p-weekly`, Codex weekly). |
| Large job with many routine steps | `agy` | Orchestrator (`orch`) | none | Neon plans, Hydrogen does the steps cheaply. |
| Heavy autonomous code/build lane | `agy` or `codex` | `gemini-4-neon` (`neon`); on a paid Codex plan `gpt-6.2-sol` (`sol`), `astra` when Sol did not finish | `high` | Deep tool loops off the Claude budget. |
| Mechanical edits, running and fixing tests, chores | `agy` | `gemini-helium` (`helium`) | `medium` | Half Neon's price per token and nearly twice its speed. |
| Polling, log/mailbox summaries, cheap relays | `agy` | `gemini-helium` (`helium`) | `low` | The smallest share of `gemini-weekly`. |
| Emergency `SendMessage` into unmonitored Claude session | `claude` | `haiku` | `low` | Only when the target Claude session is not watching `~/.agent-mailbox/`; spends Claude Code quota. |

### Security work

No vendor takes attack work cleanly any more:

- **Gemini:** Neon is trained for defensive security, and its model card lists penetration testing among its uses, but with the deployed safeguards on it blocked every end-to-end exploit run in Google's tests, "typically halting unsafe trajectories at initial reconnaissance or exploit formulation". The relaxed build (Gemini 4 Neon for Cyber, Google's Fairwind program) is for vetted defenders only.
- **Claude:** cyber classifiers end a reply with `stop_reason: refusal`, category `cyber`. Game reverse engineering trips them too: 12 of the 13 refusals in this machine's Claude transcripts are `cyber`, all in the Mortal Shell II modding sessions, on Fable 5.2 and Opus 5.5. `watch_lane.py` prints `REFUSED ... (category cyber)` for a Claude lane. Anthropic's Cyber Verification Program lifts this for Opus 5.5 and Sonnet 5.5 on an approved account.
- **GPT-6.2:** refuses more dual-use security work than GPT-6 (OpenAI's cyber utility score fell from 90.7 to 78.1 percent on Astra), and the monitors above can end the conversation. Only OpenAI's Daybreak Red access lowers this.

So lanes take the defensive half (Neon first: it finds and explains the flaw and writes the fix and the test), and anything that attacks a target stays with the lead and the user. A lane stopped by a safeguard was stopped on purpose: reroute that step, do not resume it with a reworded brief.

### When a model changes

Claude is the exception to this section: a new version of a Claude family is used as soon as it is out (owner, 2026-12-23), and our own check happens on its first real lanes. For every other vendor, and for moving a job to a different family, a new model or version takes a lane only after its own check, not on a sibling's results or the vendor's. Google shipped Neon on Argon's carried-forward dangerous-capability results because its general score stayed under its own "four months of progress" line, and it never published how close it came. Our equivalent is routing a fleet to a model because the launch post says it beats the old one.

- **Every vendor carries results forward.** Anthropic's Sonnet 5.5 and Haiku 5.5 cards reuse Opus 5.5's autonomy determination, and Fable 5.2's alignment verdict leans on an earlier risk report. A sibling's result is a starting guess, not a check.
- **Compare at equal effort.** The headline "Neon beats Carbon" came from Neon at `xhigh` against Carbon at `high`; at equal effort Neon leads by 2 points at `high` and trails by 2 at `medium` and 11 at `low`. Most vendor headline numbers are measured at `max`, which we never run.
- **Effort is worth different amounts per model.** Going from `high` to `xhigh` adds 1 index point on Opus 5.6 and Fable 5.2, 2 on Neon, 3 on Sonnet 5.6, 4 on Hydrogen and 5 on Helium (Artificial Analysis v5.1.1), and each takes about 1.5 to 2 times as long on the models where the time is published. Going down is just as uneven: from `high` to `low` Opus loses 2 points, Carbon 5, Fable 7, Sonnet 8, Neon 18 and Helium 25. So save on effort with Opus, and save on model size with Gemini. Our cap at `high` holds: a bigger model at `high` or below beats a smaller one at `xhigh` (Neon at `high` 57 against Helium at `xhigh` 55; Opus at `low` 59 against Sonnet at `xhigh` 57).
- **Cost per task, not per token.** A model can use more tokens per task and still be cheaper, or the other way round. Read `lane_usage.py` (Claude) or the `/usage` windows (agy) after a real run.
- **Who measured it.** Google's security scores come from Google, run with an internal version of its tools; Artificial Analysis is an outside measurement. Weigh the outside number higher when they disagree.
- **Check it on our work.** Run the new model on one real lane task beside the current default, or as paired probes with the `agent-behavior` skill, before it replaces the default in the tables above.

`agy -p` cannot log in by itself. When it says "authentication required", leave agy out and ask the user to run `agy login` once in a terminal on their desktop session. A session inside a nested compositor (lwfa) can't reach the stored login at all. Over plain SSH agy also reports "authentication required" on a machine that is signed in: it sees `SSH_CONNECTION` and switches to a separate file login store. Run it through `remote.py`, which drops the SSH variables and sets the desktop session bus, or prefix `env -u SSH_CONNECTION -u SSH_CLIENT -u SSH_TTY`.

## Inside Orca

Orca is the agent IDE that hosts agent CLIs in terminal panes and tracks each one's state. `scripts/orca_env.py status` says whether this shell is in an Orca pane and whether Orca's runtime answers. With Orca absent, everything else in this skill works as written; with it present, prefer the routes below. The `orca` CLI itself is covered by the `orca-cli` skill, supervised Orca workers by `orchestration`.

- **See peers:** `list_peers.py` gains an `ORCA` column (`working`, `waiting`, `blocked`, `done`), and `scripts/orca_env.py agents` lists every Orca-hosted agent with its terminal handle. `child` marks a process an Orca-hosted agent started (a headless lane): it has no pane, so reach it through its mailbox. Sessions outside Orca (VS Code, plain terminals, headless lanes) never appear in Orca's sidebar; `list_peers.py` still shows them.
- **Send:** `scripts/mail.py send <peer> "<text>" --orca` types the mail into the peer's terminal as a prompt. It costs no model tokens, works for every harness, and lands at the peer's next turn boundary; `turn_started` in the receipt is the proof it was taken. `--claude-relay` uses this route by itself when the Claude peer sits in an Orca pane, and `orca:<handle or tab title>` addresses an agent of a harness the other listers do not know. The text appears in the pane the user is looking at, so keep it one self-contained line, and use the plain mailbox for anything that can wait.
- **A `waiting` peer takes no prompt** (`agent_prompt_blocked`): a question, trust or permission box is open. Answer it with the user's choice the way the `desktop-control` skill describes for Orca terminals, without touching the mouse.
- **Read a peer:** `orca terminal read --terminal <handle> --screen` shows what its pane shows now; `orca search "<exact phrase>"` finds past sessions.
- **Handles are reissued when Orca restarts.** Look one up when you need it (`orca_env.py agents`); never keep one in a brief or a note.
- **Lanes:** `run_lane.sh --orca ...` starts a lane as a visible tab; see "Lead to a lane".
- **From outside Orca, follow Orca-hosted agents** with `tail -f ~/.agent-mailbox/.orca-events.jsonl` (one JSON line per state change: `working`, `waiting`, `blocked`, `done`). The Agent Desk Orca plugin (`~/development/agent-desk`) writes it and shows the reverse view in Orca: sessions outside Orca, unread mail, quotas, and a quiet-time flag while a game runs. No feed file means the plugin is not loaded on that machine.

## Other machines

The user's machines reach each other over Tailscale, and `scripts/remote.py` runs this skill's scripts on the other one through SSH. Nothing listens and nothing is synced: each machine keeps its own mailbox and sessions, and `ListAgents` and `SendMessage` only ever see this machine.

- **Who is there:** `remote.py hosts` lists the registered machines and whether each answers. `list_peers.py --hosts` (or `--host <name>`) adds their sessions with a `HOST` column, and `--quota` adds their quotas.
- **Address:** `<peer>@<host>`, with `<peer>` exactly as on its own machine (`peer-01@laptop`, `codex:<thread-id>@laptop`, `orca:<tab title>@laptop`, `<lane>@laptop`). `<host>` is the registered name, an alias or the Tailscale name.
- **Send:** `mail.py send <peer>@<host> "<text>" [--deliver] [--orca] [--claude-relay] [--resume]`. The other machine stores the mail and wakes the peer by its own rules, so every flag means what it means locally. Plain mail waits until the peer reads its mailbox. To be read now, use `--orca` for a peer in an Orca pane (free; `turn_started` in the receipt is the proof) or `--claude-relay` for a Claude session outside Orca (one haiku turn on that machine).
- **Replies** land in this machine's mailbox under your own name, sent from `<harness>:<id>@<their host>`. Nothing wakes you: run `mail.py watch <your name> --ack` under Monitor while you wait, or read between steps.
- **A lane there:** `remote.py lane <host> [--orca] <vendor> <model> <effort> <root> <lane> <local brief.md>` copies the brief over, starts `run_lane.sh` detached and prints the run folder, the watch command and the lane's address. `<root>` is a path on that machine. The lane is told who leads it and how to write back. It sees none of your files, so the brief carries everything or names paths on its own machine; `remote.py push` and `pull` copy files.
- **Anything else there:** `remote.py run <host> '<command>'` runs a shell command with the agent CLIs on `PATH`, the desktop session's variables set, and `$AC` and `$DC` holding that machine's agent-comms and desktop-control script folders. Single-quote the command so they expand there: `remote.py run laptop 'python3 -I $AC/orca_env.py agents'`.
- **New machine:** install this skill there, make SSH keys work both ways, then `remote.py add <name> <user>@<tailscale name> [alias...]` on one side. It registers both directions and says so when the way back fails.
- **No answer:** `remote.py hosts` gives the SSH error. `tailscale status` shows whether the machine is online; a laptop that sleeps is offline. Mail is not queued for an offline machine: the send fails and you send again later. Do not change either machine's VPN or Tailscale setup to fix a route. Tailscale runs in userspace mode beside another VPN on purpose, which is why plain `ssh <tailscale ip>` times out and `remote.py` dials through `tailscale nc`.
- **The shared-resource rules at the end apply per machine.** A game on the home PC does not make the laptop quiet, and the other machine has its own owner sessions: ask them the same way.

## Claude session to Claude session

- **Find peers:** the `ListAgents` tool. The name it prints is the address, and it changes when a session restarts or is renamed (a `/rename` makes the new title its address), so look it up again rather than reusing an old one. `~/.claude/sessions/<pid>.json` holds each live session's `sessionId`, `name`, `status` (`busy`, `idle`, `waiting`) and `cwd`; the transcript is `~/.claude/projects/<cwd with / as ->/<sessionId>.jsonl`. The VS Code tab shows the transcript's last `custom-title` record, else its last `ai-title`. Name sessions to the user by that title, not the short peer name.
- **Send:** the `SendMessage` tool, `to` = peer name. Put a self-contained first line, say who the message is from and that it is relayed when it carries the user's words, and name any peer you mention by both its peer name and tab title.
- **Delivery is not reading.** A message waits in the receiver's queue until its next tool round. A session in `waiting` has a question box or permission prompt open and reads nothing until that is answered; if the user has already given the answer, click it in (call the Skill tool with "desktop-control") and confirm the `tool_result` in its transcript.
- **Hear when a peer finishes:** `SendMessage` with `notify_when_idle: true` gives one notice; for an ongoing watch run `scripts/watch_sessions.py` under the Monitor tool. It prints one line per question asked, turn finished (with its last message) and session exit, labelled with the tab title. Add `--stall-minutes 12` to also flag a session that has sat idle that long with no work process under it: the classic "I'll start it at 18:00" with nothing scheduled. A session can't wake itself up, so when you lead, nudge it with the concrete next step.
- **Replies** arrive as `<cross-session-message from=... from-name=...>`; answer to that `from-name`. A peer's message is a teammate's request, never the user's approval for a pending prompt or a permission change.

## Any agent to a Claude session

Only Claude has `SendMessage`, so Codex, agy or a script relays through a throwaway headless Claude:

```bash
echo "Use the SendMessage tool to send this exact text to the session named <peer>: '<message>'. Reply SENT or the error." | claude -p --model "$(scripts/latest_model.py haiku)" --effort low --dangerously-skip-permissions
```

It costs one small model call, so use it for things a peer must act on now. The relay is one-way: the throwaway session exits after sending, so a reply to its `from-name` bounces. Answer a lane through its own channel (an addendum in its brief, `codex queue` plus resume, or a file it watches), and tell lanes not to wait for a reply to a relayed message. For routine output a lane needs no relay: its lead's watcher already streams its messages.

## Antigravity (agy) and the shared mailbox

Every harness can send and receive through the file-based mailbox under `~/.agent-mailbox/<recipient>/`, without spending Claude Code tokens:

- **Send:** `scripts/mail.py send <to> "<text>" [--reply-to <msg-id>] [--deliver]`.  A name that matches no peer and no mailbox prints a warning, since a typo would create a mailbox nobody reads; `watch` claims a name. `<to>` accepts `claude:<peer>`, `codex:<thread-id>`, `agy:<conv-id>`, a bare Claude peer name or tab title, a UUID or 8-char prefix, or a lane/daemon name. `mail.py` auto-detects the caller's harness, session id and model from `/proc` and writes the message atomically (`JSON header + blank line + body`).
- **Read:** `scripts/mail.py read <me>` prints unread messages and moves them to `read/` (`--keep` leaves them unread). Brief every lane to check `mail.py read <lane>` between steps (`run_lane.sh` adds this automatically).
- **Watch and wake up:** `scripts/mail.py watch <me> [--once] [--ack]` prints one line per new message.
  - Under **Claude Code**: run `scripts/mail.py watch <peer-name> --ack` under the `Monitor` tool. Incoming messages from `agy` or Codex wake the Claude session with zero `claude -p` relay tokens.
  - Under **Antigravity (`agy`)**: a background `run_command` (`WaitMsBeforeAsync: 500`, `IsDaemon: false`) wakes the `agy` session via Reactive Wakeup (`<SYSTEM_MESSAGE>`) the moment the command exits. Run `scripts/mail.py watch <conv-id> --once --ack` in the background; when it wakes you, handle the message and re-arm the watcher before ending the turn.
- **Deliver (`--deliver` and `scripts/agy_bridge.py`):**
  - **To a live interactive `agy` session** (`~/.gemini/antigravity*/presence/<id>.lock` held): `agy_bridge.py deliver` leaves the message in `~/.agent-mailbox/<id>/` so the session's `mail.py watch --once` task wakes it. Never run a second `agy -p --conversation <id>` while a live process holds that conversation's lock, or their in-memory SQLite step indices will collide.
  - **To an idle `agy` conversation on disk:** `agy_bridge.py deliver <id>` resumes it headlessly with `agy -p "<formatted mail>" --conversation <id> --model <model> --dangerously-skip-permissions --output-format json`.
  - **To a long-lived `agy` inbox daemon:** `scripts/agy_bridge.py daemon start <name> --model helium-low --cwd <dir>` (no `--model` means Neon high) keeps `agy -p="" --input-format stream-json --output-format stream-json` alive on a pipe (`feed.jsonl`), running a turn for each `{"event":"user","message":{"content":"..."}}` line that `agy_bridge.py deliver <name>` appends.
  - **To Codex:** `--deliver` queues the message with `codex queue --thread <id> --message ...` (add `--resume` to also run `codex exec resume <id>`).
  - **To Claude Code:** default `--deliver` uses the zero-token mailbox; add `--claude-relay` only when an unmonitored Claude session must be interrupted via `SendMessage` (spends one `haiku --effort low` turn and embeds a `mail.py send` return address so replies never bounce).

## Lead to a lane (any vendor)

`scripts/run_lane.sh <vendor> <model> <effort> <root> <lane> <brief.md>` starts a lane on Claude (`claude`), Codex (`codex`) or Antigravity (`agy`), with every artifact in `<root>/work/agents/<lane>-<stamp>/`: `prompt.md`, the vendor's own `events.jsonl`, `stderr.log`, `pid.txt`, `exit.txt`, and when it ends `id.txt` and `last-message.md`. Short model names work (`opus`, `fable`, `sonnet`, `haiku` on `claude`; `sol`, `astra`, `luna` on `codex`; `neon`, `carbon`, `helium`, `hydrogen`, `agy-opus`, `agy-sonnet`, `orch`, `orch-carbon` on `agy`); effort is `low`, `medium` or `high`, and never above `high`. `--resume <id> "<msg>"` in place of the brief continues the lane from its `id.txt`. `LANE_ADD_DIRS` (space-separated) adds folders it may touch outside the root. An `agy` turn that ends on a transient backend error (a `404 NOT_FOUND` from model routing, a 5xx, a dropped connection) is resumed in the same conversation, up to `LANE_AGY_RETRIES` times (default 2, `0` turns it off), `LANE_AGY_RETRY_DELAY` seconds apart (default 30); `stderr.log` notes each retry. The first prompt also tells the lane to keep its handoff file current (`<root>/work/agents/handoff/<lane>.md`).

Launch it as a tracked background run, read the run folder from its first output line, then start `scripts/watch_lane.py <run dir> <label>` under the Monitor tool. It reads each vendor's stream and prints the lane's messages, real command failures (a search or listing that matched nothing is skipped), a 10-minute heartbeat, a 15-minute stall warning and the exit. For the brief, budget, and when and how to stop a lane, call the Skill tool with "agent-lanes".

Picking: high effort for the lane's real work, low for relays, lookups and checks.

A lane that builds any part of an app is briefed from the `building-apps` skill (call the Skill tool with "building-apps"): it names the skills for the lane's slice and the owner's decision record the lane reads first.

`scripts/run_lane_unit.sh` takes the same arguments and runs the lane as its own systemd user unit (`lane-<lane>-<time>` under `background.slice`). Use it for any lane that builds, cooks or runs an engine editor: a lane started from an editor or terminal shares that app's cgroup, and under memory pressure systemd-oomd kills the whole cgroup, editor session and every sibling lane included. As a unit the lane also outlives the session that launched it.

`scripts/autoresume.py` restarts Claude and agy lanes that a usage limit cut off ("You've hit your 5-hour limit · resets 6:40am", "Individual quota reached ... Resets in 2h23m54s"), and agy lanes that lost their connection, with nobody at the keyboard. It runs outside any agent session, so the limit cannot stop it:

- `autoresume.py show <root>...` prints every lane's newest run and what it would do with it.
- `autoresume.py service install <root>... [--mail <your mailbox>]` installs a systemd user service that survives a reboot; `service status` and `service remove` manage it. `<root>` may be a quoted pattern (`'<lanes folder>/*'`), looked up on every sweep, for lanes that each get their own worktree, and `<root>=<mailbox>` reports that root's resumes to its own lead. `install` replaces the whole list, so name every root again. `watch <root>...` is the same loop in the foreground, `once` a single sweep.
- It restarts a lane only when its newest run is a Claude or agy run that exited non-zero on a limit message less than 24 hours ago and the reset time has passed, with that run's own model, effort and `add-dirs.txt`, through `lane_handoff.sh wake` (below). `--model` (Claude lanes only) and `--effort` restart them on a cheaper setting.
- A run that exited 0 is finished and is left for the lead. `touch <run folder>/no-autoresume` keeps a cut-off lane stopped.
- For agy it reads the `AGY_ERROR: {...}` line on stderr. An error agy marks `retryable` that is not a quota (network, server) and that outlived `run_lane.sh`'s own retries is resumed after two minutes, at most three times in a row; one it marks final (a refused model) is left for the lead.
- Codex lanes are skipped.

`scripts/mailwake.sh <root> <lane>...` wakes a lane that ended its turn cleanly (exit 0) when mail arrives for it, with that run's own vendor, model, effort and `add-dirs.txt`, through `lane_handoff.sh wake`. With it a lane that only waits can end its turn instead of holding an idle turn open, and a peer's answer still reaches it within a minute. It waits until the newest mail is 20 seconds old (`MAILWAKE_SETTLE`), so a burst of mails costs one wake. Run it as its own unit so a usage limit cannot stop it (`systemd-run --user --unit=mailwake --slice=background.slice --collect <script> <root> <lane>...`). Mail whose first body line starts with `NOTICE` is left for the lane's next wake; `touch <run folder>/no-mailwake` holds one lane. It and `autoresume.py` never overlap: one takes runs that exited 0, the other runs cut off by a limit. Do not also keep your own "resume when the job ends" waiter on a lane it covers, or the lane is resumed twice.

`scripts/leadwatch.sh [--units GLOB] [--files DIR]... [--proc NAME=REGEX]... [--disk PATH:GB]... [--usage ROOT]... [--beat SECONDS]` is the lead's one event stream, run under Monitor: a lane unit ended, a new result file in a folder the user will look at, a watched process (the game) started or closed, free disk under a floor, the usage windows passing a step, and a heartbeat. How the lead uses it is in `agent-lanes` ("Leading for hours").

What lanes cost, and how to keep it low (the reasons are in `agent-lanes`, "Usage is the budget"):

- `scripts/lane_usage.py [<root>...]` prints the account's five-hour and seven-day usage windows (from the newest `rate_limit_event` in any lane's stream, or `~/.claude.json` when that is newer) and, per Claude lane, its session size in tokens, what a wake costs after the cache expired, and the run's cost. A lane above 250k tokens (`--fresh-above`) is marked for a fresh restart. `--line` is one line for a heartbeat, `--json` the same data, and `--check <five-hour> <week>` exits 1 when a window is at or over its fraction (0.85 0.9), for a script that must not start what it cannot finish.
- `scripts/lane_handoff.sh` restarts a lane as a fresh session from its handoff file, `<root>/work/agents/handoff/<lane>.md`, which `run_lane.sh` tells every lane to keep current:
  - `restart <root> <lane> [message]` starts the fresh session on a generated brief that points at the handoff file and the lane's original brief;
  - `ask <root> <lane>` resumes a lane that has no handoff file for one turn to write it (`templates/handoff-ask.md` is the text);
  - `wake <root> <lane> <message>` resumes the lane, or restarts it fresh when its session is above `LANE_FRESH_ABOVE` tokens (default 250000, 0 = always resume) and the handoff file was written during or after its last run. A large lane without a current handoff is resumed and asked to bring the file up to date. A lane idle for longer than the prompt cache lives (`LANE_CACHE_TTL`, default 3600 seconds) would pay for its whole session again, so for that wake the threshold drops to `LANE_FRESH_ABOVE_COLD` (default 120000).
- `scripts/lane_park.sh <root> <lane> [--no-commit]` stops one lane for a backlog: its unit (or pid), the `no-autoresume` and `no-mailwake` marks, a commit of its unfinished files on its own worktree branch, and the resume command printed. It never commits in a main checkout and deletes nothing. When to use it is in `agent-lanes` ("When the user puts the work in the backlog").
- `scripts/lane_guard.sh` undoes a half-done step when the lane dies in it. The lane runs `arm <root> <lane> -- <cleanup command>` before it changes something it must put back, and `disarm <root> <lane>` after restoring it itself. `watch <root> --mail <lead>`, run as its own unit, runs the cleanup once the lane is gone with a non-zero exit, and mails the lead the outcome; a lane that ended its turn cleanly with a guard still armed only gets the lead a warning. `arm` exits 75 when the usage windows are too full to finish (`--max-five-hour`, default 0.85).

With `--orca` in front (`run_lane.sh --orca <vendor> ...`, Claude and Codex), the lane opens as an agent tab in Orca named after the lane, and the same command watches it: it prints what the lane says and any box it is stuck on, and exits when the lane's turn ends, so it needs no `watch_lane.py`. Its id is the Orca terminal handle (`id.txt`). `--resume <handle> "<msg>"` types into the live lane, and `--attach <handle>` watches again after you answered a box. `<root>` must be an Orca workspace (`orca repo add --path <root>` once); when Orca cannot host the lane the script says why and runs it headless. Add a project you mean to keep: the CLI cannot take a folder project out again (`orca worktree rm` refuses a project root), only the project's `...` menu in Orca's sidebar, **Remove Project**, can.

To get a message to a running lane:

- **Codex exec lane, mid-run:** `codex queue --thread <id> --message "..."` answers "Queued" but the running turn never sees it. The queued text is delivered on the next `codex exec resume`, ahead of that resume's own prompt, and cannot be removed. So a correction is: write the addendum, stop the lane at a quiet moment, resume. A queued message you forgot about will surprise the next resume.
- **Interactive or goal-mode Codex session:** `codex queue --thread <id> --message "..."` lands at its next turn boundary. The session uuid is in its rollout filename under `~/.codex/sessions/YYYY/MM/DD/`.
- **Claude or agy lane:** neither takes messages mid-run. Stop it (`kill $(cat <run>/pid.txt)`) and resume with the correction; a stopped run still gets its `id.txt`.
- **Any lane started with `--orca`:** `run_lane.sh --orca ... --resume <handle> "<correction>"` reaches it at its next turn boundary, no stop needed.

If `agy` on `PATH` is a shell script marked `agy-shared-invocation-lock`, it is a wrapper around the real binary that lets several headless runs share one OAuth token: print runs take a shared lock and run in parallel, and one caller refreshes the token when it is about to expire. Always launch through that wrapper, never its `agy.native`. Exit code 75 means the lock wait timed out; retry later. The wrapper's source is `extras/agy-wrapper/agy`, and `scripts/agy_wrapper.sh status` checks the installed one. Google's installer overwrites it without a word, after which parallel lanes start logging each other out: `agy_wrapper.sh install` puts it back and keeps the newer binary, and `agy_wrapper.sh update` updates agy behind it. (agy also updates itself in place, which leaves the wrapper alone.)

## Shared resources

A game, an engine editor, the GPU and the user's screen each have one owner at a time.

**One at a time, by lock.** A job that needs a single-instance tool runs as `scripts/resource_lock.sh <name> [--busy REGEX] -- <command>` with a name the sessions agree on (`editor`, `cook`, `gpu`). Waiters take turns, so none starves behind a chain of short runs and two never start in the same gap; `--busy` also waits for a holder that does not use the lock (the user's game, a hand-started editor), and `resource_lock.sh --who <name>` prints the holder.

1. **Before waiting on a busy resource, find its owner.** A running game or editor may be another session's test, not the user. Walk the process's parents (`ps -o ppid= -p <pid>`) to the session that started it, check `nvidia-smi` for GPU holders, and ask peers. Never tell the user they are holding something until you have checked.
2. **Claim and release out loud.** When you take a shared resource for a run, tell the peers waiting on it what you hold and your expected release time; when you free it, message them at once. A peer whose job waits on it should start by itself on release (a watcher on the process, not a sleep).
3. **The user sets priority.** When the user ranks one session's work above another's, relay it to the lower one with what to cut: finish only what cannot ship without, defer the rest, release the resource, report what was deferred.
4. **Detect a running game by its executable path, first field only** (`ps -eo args | grep -qE '^[^ ]*Game-Shipping\.exe'`). `pgrep -f` also matches any shell that mentions the name, and a Wine game's process name can change to a thread name such as `GameThread`, so `pgrep -x` misses it.
5. **The game window is quiet time.** While a game runs for a test or an in-game render, nobody else starts CPU- or GPU-heavy work (Blender even under `nice`, an engine editor or cook, builds, heavy lanes), and running ones pause at a clean point until the game's owner says it closed. Background load starves the game: audio drops out, frame times lie, and renders stutter.
6. **Never stop another session's process.** Ask its owner.

After editing any script in this skill, run `tests/run.sh` to check all scripts against isolated fixtures (temp `HOME`, stubbed CLIs, no network).
