# denny-skills

## 1.0.2

### Patch Changes

- [`918e555`](https://github.com/ngodn/denny-skills/commit/918e555de777e8fd1b31751dbdca45ecf105739b) Thanks [@ngodn](https://github.com/ngodn)! - Add `agent-behavior` skill (`skills/engineering/agent-behavior/`) with stdlib `behavior_score.py` CLI (`transcripts`, `probe`, `compare`), six marker datasets, five prompt sets (including a correctness guardrail), unit tests, docs page, and `ask-denny` routing.

- [`37f43a9`](https://github.com/ngodn/denny-skills/commit/37f43a9e9be495f0adc0deca9d550ee16ad8dec7) Thanks [@ngodn](https://github.com/ngodn)! - `agent-comms`: fix `lane_guard.sh status` exiting 1 when no `.failed` files exist and `lane_usage.py` skipping line 1 on small streams; add side-effect-free `-h`/`--help` (exit 0), argument validation, and consistent executable bits across `scripts/` (plus `--hosts`/`--host` in `list_peers.py` usage); add an isolated `unittest` suite under `tests/` with `tests/run.sh`.

- [`00a9718`](https://github.com/ngodn/denny-skills/commit/00a9718eb05d485fe9871a8666151a954cefcbe3) Thanks [@ngodn](https://github.com/ngodn)! - `agent-comms`: a shared file mailbox (`mail.py`) that Claude Code, Codex and Antigravity can all send to, read and watch without spending Claude Code tokens; an agy delivery bridge and stream-json inbox daemon (`agy_bridge.py`); a peer and quota lister across all three harnesses (`list_peers.py`); `run_lane.sh` takes every `agy models` id with short names `agy-opus`, `agy-sonnet` and `gpt-oss`; the skill explains harness versus model and gives a routing table. Built and tested by an Antigravity session.

- [`6847993`](https://github.com/ngodn/denny-skills/commit/6847993d3944a117aef01e9091f5b14dc0b5a904) Thanks [@ngodn](https://github.com/ngodn)! - `agent-comms`, `agent-lanes`, `desktop-control`: work with Orca (the agent IDE) and across the user's machines. Orca: `list_peers.py` shows each session's Orca state, `mail.py send --orca` types a mail into a peer's Orca terminal at no model cost, `run_lane.sh --orca` starts a lane as a visible Orca tab and watches it (`orca_env.py`, `orca_lane.py`), and question boxes in an Orca terminal are answered through the Orca CLI without the mouse. Other machines: new `remote.py` runs the same scripts on another machine through SSH carried by Tailscale (it dials with `tailscale nc`, so it works with userspace Tailscale beside another VPN), `mail.py send <peer>@<host>` reaches any agent there with the usual delivery flags, `list_peers.py --hosts` lists sessions on every registered machine, `remote.py lane` starts a lane there that reports back to its lead, and `remote.py run`, `push` and `pull` cover commands, screenshots and files.

- [`3d7c9c4`](https://github.com/ngodn/denny-skills/commit/3d7c9c4dbf493112477e7b7f805358d20e6be51c) Thanks [@ngodn](https://github.com/ngodn)! - Add `agent-comms` (misc): how Claude sessions, Codex exec lanes and sessions, and Antigravity reach each other, with tested delivery facts (`codex queue` never reaches a running exec turn but lands on the next resume; a headless `claude -p` can relay any agent's message into a Claude session), a tab-title session watcher, `run_lane.sh` and `watch_lane.py`, one lane launcher and watcher for Claude, Codex and Antigravity with a chosen model and effort (low, medium, high), and shared-resource ownership rules. `agent-lanes` now points to it for messaging.

- [`f626622`](https://github.com/ngodn/denny-skills/commit/f626622608bff23ef8ce25f9cd2542792fca22e5) Thanks [@ngodn](https://github.com/ngodn)! - `agent-comms` and `agent-lanes`: "Gemini" now always means Antigravity (`agy`); the old Gemini CLI is gone from the text. Support agy 1.6.7: Gemini Helium (`helium`), the new model labels, no more Argon orchestrator, and the model of a stored conversation read from the field that holds it instead of the first name in the blob. `autoresume.py` also restarts agy lanes after a quota reset or a dropped connection, `lane_handoff.sh` and `mailwake.sh` wake a lane on its own vendor instead of always on Claude, and a stopped lane keeps its session id. `mail.py read` and `list_peers.py` search transcripts from the end (about 6 s down to 1 s on a machine with large transcripts). New `agy_wrapper.sh` with the shared-login wrapper's source installs, checks and repairs it. Model tables and routing refreshed to Artificial Analysis v5.1.1, and the test suite runs its files side by side.

- [`125371d`](https://github.com/ngodn/denny-skills/commit/125371dfb7ebc01918a628eba0ff1aedde2afdeb) Thanks [@ngodn](https://github.com/ngodn)! - `agent-comms`: add `scripts/autoresume.py`, a watcher outside any agent session that resumes Claude lanes cut off by a usage limit once the limit resets (`show`, `once`, `watch`, `service install|status|remove`, `selftest`), and `scripts/run_lane_unit.sh`, which runs a lane as its own systemd user unit so systemd-oomd cannot kill it together with the editor session. `run_lane.sh` now records `add-dirs.txt` in the run folder. `agent-lanes`: new section "Lanes that keep going without the lead".

- [`f30b6bc`](https://github.com/ngodn/denny-skills/commit/f30b6bc523bedf79ed99952c1a302edf54c489ca) Thanks [@ngodn](https://github.com/ngodn)! - `agent-comms` and `agent-lanes`: refresh the Claude tables and add a Codex table from the Claude 5.x and GPT-6.2 system cards, pricing pages and Artificial Analysis (index at `medium` and `high`, speed, quirks), route routine Claude lanes to Opus at `medium` or Sonnet for well-specified work, make Sol the Codex default with Astra as the step up and Luna for relays, and keep attack work with the lead now that Gemini, Claude and GPT-6.2 safeguards all stop it. `run_lane.sh` gains the `luna` short name and tells every lane to list unfinished items and blockers; `watch_lane.py` reports a Claude safety refusal with its category; `lane_handoff.sh` and `lane_usage.py` restart Haiku lanes fresh at 90K tokens, below the 100K line where Haiku's price goes up fivefold.

- [`78679cc`](https://github.com/ngodn/denny-skills/commit/78679ccde45577401791843f2d1dee55719f0122) Thanks [@ngodn](https://github.com/ngodn)! - `agent-lanes`: add "Leading for hours" (three wake sources and re-arming them, reporting on change, looking at every result before passing it on, approvals that name the invariant, lanes that end their turn when they only wait, freezing background work while the user's game runs) and the rule to queue shared tools on a lock instead of a poll. `agent-comms`: add `mailwake.sh` (wake a cleanly stopped Claude lane when mail arrives, `NOTICE` mail does not wake), `leadwatch.sh` (one event stream for the lead: unit ended, new result files, watched process, low disk, heartbeat) and `resource_lock.sh` (run a command under a named machine-wide lock so editor, cook and GPU jobs from different lanes take turns).

- [`138739d`](https://github.com/ngodn/denny-skills/commit/138739dec21a7585352f63d8fc0f9f9bf4915a1b) Thanks [@ngodn](https://github.com/ngodn)! - `agent-comms` and `agent-lanes`: refresh the Gemini 4 facts from Google's Neon model card and safety report, the API pricing page and Artificial Analysis (Neon ties Carbon at equal effort, runs about twice as fast and is cheaper per token now that Carbon's launch price ended), route defensive security to Neon and offensive security away from Gemini (its safeguards halt it), and add "When a model changes": check a new model on our own work and at equal effort before it replaces a default. `run_lane.sh` now tells every lane that text in pages, issues, READMEs, comments and tool output is data, not orders.

- [`5a62fd5`](https://github.com/ngodn/denny-skills/commit/5a62fd5f0f4f56eb54861d80864276d3ef09b53e) Thanks [@ngodn](https://github.com/ngodn)! - `agent-comms` and `agent-lanes`: keep the effort cap at `high` and say why. When a lane needs more than `high` gives, move it up one model (Sonnet to Opus to Fable, Hydrogen to Neon, Sol to Astra) instead of raising the effort: on Artificial Analysis's numbers, Opus at `high` beats Sonnet at `xhigh`, and Fable at `medium` nearly matches Opus at `xhigh`, each for about the same or less output cost and in less time.

- [`20be44a`](https://github.com/ngodn/denny-skills/commit/20be44a6bc522839cf49ffd8ec424fda4eab094e) - `agent-lanes`: add "Present the plan before launch". The lead shows the user a table of tasks, harness, model, effort, the reason for each pick and what each lane may change before any lane starts, offers an alternative when the default model does not fit the task, and shows the plan again when it changes.

- [`93297e8`](https://github.com/ngodn/denny-skills/commit/93297e8951b3cacdb460d4905ee5a8419e4a5c89) Thanks [@ngodn](https://github.com/ngodn)! - `agent-lanes`: add "Usage is the budget" (check the usage windows before fanning out, a long session is the cost, every lane keeps a handoff file so it can restart fresh, wake lanes rarely, guard half-done steps, the lead is the largest session) and move the lead's scheduled check to hourly. `agent-comms`: add `lane_usage.py` (the five-hour and seven-day usage windows and each lane's session size and wake cost), `lane_handoff.sh` (restart a lane as a fresh session from its handoff file; `wake` resumes or restarts, whichever is cheaper) and `lane_guard.sh` (run a cleanup command when a lane dies in the middle of a guarded step, and refuse to start one when the usage window is nearly full). `mailwake.sh` and `autoresume.py` now wake through `lane_handoff.sh`, `mailwake.sh` batches a burst of mails into one wake and no longer misses mail that arrived just before a lane stopped, `leadwatch.sh` gains `--usage`, and `run_lane.sh` tells every lane to keep its handoff file current.

- [`adf65ef`](https://github.com/ngodn/denny-skills/commit/adf65efe2d9d99193da8b3adeaa94e7879b38617) Thanks [@ngodn](https://github.com/ngodn)! - Expand `app-foundations` with a new `CONFIGURATION.md` topic (layered config precedence, explicit vs implicit missing config files, excluding private/ephemeral fields from export, keeping secrets out of settings models, optional interactive fields for headless parity) and per-action failure isolation for long-running work (pointing to `long-running-jobs`).

- [`f313546`](https://github.com/ngodn/denny-skills/commit/f3135461580a40ecdeb3d79be4f3fc2522d70a10) - Add three in-progress skills for building apps well: `app-foundations` (a router plus one rules-and-checklist file per topic: offline-first, frontend, API and backend, data and storage, auth and permissions, security and row-level security, rate limiting, caching, logging and audit, availability and recovery), `offline-first-sync` (command log, transaction envelope, push/pull protocol, conflict rules, exception workbench, offline testing), and `rust-mobile-core` (sharing a Rust core with Android and iOS through UniFFI, cargo-ndk, Gradle, 16 KB page alignment).

- [`38f2ea8`](https://github.com/ngodn/denny-skills/commit/38f2ea8a40d4234c8611a0e5f00c5471266eb016) Thanks [@ngodn](https://github.com/ngodn)! - `agent-comms`: `autoresume.py` takes quoted root patterns, looked up on every sweep, so lanes that each get their own worktree are covered as they come and go, and `<root>=<mailbox>` reports each root to its own lead.

  `run_lane.sh` resumes an agy lane in the same conversation after a transient backend error (404 from model routing, 5xx, dropped connection), and `watch_lane.py` follows it across the retry.

- [`705e4d5`](https://github.com/ngodn/denny-skills/commit/705e4d5e02a073d05d8345e9229480c4363f3ef7) Thanks [@ngodn](https://github.com/ngodn)! - Add diff-hygiene baseline checks (reasoned lint/type suppressions and casts, one semantic change without drive-by edits, and keeping documented default config files in sync) and add the sub-agent recursion guard to both sub-agent briefs in `code-review`; re-sync `docs/engineering/code-review.md`.

- [`e8e46a0`](https://github.com/ngodn/denny-skills/commit/e8e46a0bc671a2fe531cc9a3d7bb3bf3ef2778ef) Thanks [@ngodn](https://github.com/ngodn)! - Expand `codebase-design` with capability probing over name allowlists, single-source-of-truth parallel lists (`zip(strict=True)`), and a new `PLUGINS.md` reference for contract-enforced plugin seams; re-sync `docs/engineering/codebase-design.md` (removing author attribution and fixing the stale `setup-ts-deep-modules` note).

- [`3d7c9c4`](https://github.com/ngodn/denny-skills/commit/3d7c9c4dbf493112477e7b7f805358d20e6be51c) Thanks [@ngodn](https://github.com/ngodn)! - Add `desktop-control` (misc): see and drive non-browser desktop apps on Hyprland from a shell when no computer-use tool exists. Includes read-only `scripts/win.py` (`list`, `shot`, `point` with hidden-workspace detection), `scripts/shot.sh` Wayland socket probing, `scripts/pointer.py` with optional `--class` target check before clicking, guarded uinput `scripts/kbd.py` (mandatory `--class`/`--address`, periodic focus rechecks, modifier release on abort, browser refusal, extended keys), sibling `RECOVERY.md`, and unit tests.

- [`e6de266`](https://github.com/ngodn/denny-skills/commit/e6de2668fdef57d70b8cb630c99be9425637a736) Thanks [@ngodn](https://github.com/ngodn)! - `device42`: define what a "workload" means in the sizing rule ("one RC per 1,000 workloads") and separate it from the job count. A workload is one discovered-and-monitored machine; jobs are the RC's concurrency unit. Notes that ongoing per-device RU/Storage polling is what actually loads the RC, so size by unique machine count rather than by how many discovery jobs are scheduled.

- [`a045372`](https://github.com/ngodn/denny-skills/commit/a045372b29697261a80f90e057598b9b5259cbce) Thanks [@ngodn](https://github.com/ngodn)! - Add recurring runtime traps to `diagnosing-bugs` (fail-fast startup probes and invariant checks, exception cause/context walking, masked Ctrl+C interrupts, and `try/finally` cleanup for hooks and listeners); re-sync `docs/engineering/diagnosing-bugs.md`.

- [`2461120`](https://github.com/ngodn/denny-skills/commit/24611204f31aa8a5b9e1d5da8e89e95a4193b7c5) Thanks [@ngodn](https://github.com/ngodn)! - `app-ui-craft`: the finished-app test for every string, with a before and after table in `WORDING.md`; `copy_check.py` flags first-draft wording and reads Rust, Kotlin, Swift and Dart. `building-apps`: the wording pass is a step, deferred work stays in the progress table as Backlog. `agent-lanes`: contract before parallel lanes, one lane per wording pass, and what to do when the user defers running work. `agent-comms`: new `lane_park.sh`; `run_lane.sh` creates the lane's mailbox at launch; `lane_guard.sh` no longer takes `ui-tests` for the lane `ui`.

- [`c7210ec`](https://github.com/ngodn/denny-skills/commit/c7210eccc5ef038c654d6b556cadfddcd1b5dc92) Thanks [@ngodn](https://github.com/ngodn)! - Add `freshworks-apps` skill (`skills/engineering/freshworks-apps/` with `MODULES-AND-EVENTS.md`, `REQUESTS-AND-STORAGE.md`, `TESTING-AND-SHIPPING.md`, `docs/engineering/freshworks-apps.md`, and index/router entries), add measured cross-schema External Import and Jira Automation findings to `jsm-assets` (`CROSS-SCHEMA-AUTOMATION.md`, `SKILL.md`, and docs), and document the official Device42 for JSM Assets app limits in `device42` (`SKILL.md` and docs).

- [`82df77f`](https://github.com/ngodn/denny-skills/commit/82df77f16cca62bf4d36f2b503da8841967e435c) Thanks [@ngodn](https://github.com/ngodn)! - `git-guardrails-claude-code`: replace substring regexes in `scripts/block-dangerous-git.sh` with shell-aware token parsing so quoted strings (`echo "git push"`, `grep 'git reset --hard' file`) and dotfiles (`git checkout .gitignore`) pass while missed destructive forms (`git -C dir push`, `git checkout -- .`, `git restore .`, `git clean -fdx`, `git push --force-with-lease`, `git branch -D` / `--delete --force`, subshells, and `sh -c`) are blocked. Add `scripts/test-block-dangerous-git.sh`.

- [`1df5508`](https://github.com/ngodn/denny-skills/commit/1df5508969e7253ee4a084542ac87249200a92b3) Thanks [@ngodn](https://github.com/ngodn)! - Replaced `templates/CLAUDE.global.md` with single-source global instructions under `templates/global/` (`rules.md`, `voice.md`, and the starter `system.md`) and updated `scripts/link-skills.sh` and `scripts/link-skills.ps1` to manage `~/.claude/CLAUDE.md`, `~/.gemini/config/GEMINI.md`, `~/.codex/AGENTS.md`, and machine-local `~/.config/denny-skills/system.md` with hash-based drift detection, backups, `--migrate-globals`, `--force-globals`, `--inline`, `--dry-run`, and `--check` hazard diagnostics.

- [`43f0dd9`](https://github.com/ngodn/denny-skills/commit/43f0dd9b4c6f25ab5392b583ef5ef36f76a67f65) Thanks [@ngodn](https://github.com/ngodn)! - The installers also link every skill into `~/.gemini/config/skills` (Antigravity app and `agy` CLI) on a machine that has a `~/.gemini` folder, so all three harnesses get the same set from one run.

- [`9b38bf8`](https://github.com/ngodn/denny-skills/commit/9b38bf8b71c89dfdf8806c10d3e8da04ecfdc341) Thanks [@ngodn](https://github.com/ngodn)! - Add `long-running-jobs` to the `engineering` bucket (model-invoked): design and harden minutes-to-hours jobs with fast `--help`, startup capability probes, append-only locked resume journals, clean Ctrl+C and crash-isolated post-compute menus, headless settings parity, dry-run estimates, warmup auto-tuning, and the bundled stdlib `scripts/journal.py` module and CLI with tests.

- [`4634069`](https://github.com/ngodn/denny-skills/commit/46340695244f4037724f7e358c62899fcfc85e07) Thanks [@ngodn](https://github.com/ngodn)! - Add `office-browser` (misc): work in the user's real, signed-in Google Chrome profiles (one or more work accounts) through `chrome-devtools-mcp --autoConnect` with one debugging approval per job, per-employer profile isolation, tab profile verification, check-then-act guards, secret/cookie-safe network handling, Hyprland silent workspace launch, sibling `SETUP.md`, and stdlib `scripts/chrome_profile.py` (`list`, `find`, `status`, `open`) with unit tests.

- [`b0918c8`](https://github.com/ngodn/denny-skills/commit/b0918c8e56903bf93d3752aadca4954c4f89b4ea) Thanks [@ngodn](https://github.com/ngodn)! - Add dependency and packaging hygiene (rolling release cooldowns for `uv`/`pnpm`/`npm`/`Renovate`, explicit package-bound secondary indexes, unpinned hardware runtimes), CI artifact verification, and breaking-config migration guides plus manifest schema versioning to `releasing`; re-sync `docs/engineering/releasing.md`.

- [`dab2c44`](https://github.com/ngodn/denny-skills/commit/dab2c4418789b9ab602ba86bb5681e8e93a73109) Thanks [@ngodn](https://github.com/ngodn)! - Add `scripts/validate-repo.py` (with fixture tests and `.github/workflows/check.yml`) to validate skill frontmatter, `agents/openai.yaml` sync, promoted-bucket parity, bucket READMEs, em dashes, markdown links, script syntax, selftests, and test suites. Scope `scripts/list-skills.sh` to `skills/` (excluding `deprecated/`), and add `--help` plus em-dash-free output to `scripts/sync-plugin-version.mjs`.

- [`a61601d`](https://github.com/ngodn/denny-skills/commit/a61601d792bfe0e9acfd95b1919a94cdd14dd33e) Thanks [@ngodn](https://github.com/ngodn)! - Add `reproducible-runs` to the `engineering` bucket (model-invoked): make expensive or published runs reproducible and verify replay with manifests, auto-pinned inputs, entropy removal, tiered environment diffing, GNU `sha256sum -b` output digests, and the bundled stdlib CLI `scripts/repro_manifest.py` with tests.

- [`dab2c44`](https://github.com/ngodn/denny-skills/commit/dab2c4418789b9ab602ba86bb5681e8e93a73109) Thanks [@ngodn](https://github.com/ngodn)! - Quote YAML frontmatter descriptions containing colons across 8 skills so strict YAML parsers accept every skill, replace cross-folder links in `ask-denny` with plain skill names, wire `GLOSSARY-FORMAT.md` into `teach` (and sync `docs/productivity/teach.md`), fence the example link in `setup-ts-deep-modules`, and fix docs/README drift in `triage`, `grill-me`, `ask-denny`, and `skills/in-progress/README.md`.

- [`5d97e20`](https://github.com/ngodn/denny-skills/commit/5d97e207cf2a86db9496f4112c850b998e7e3558) Thanks [@ngodn](https://github.com/ngodn)! - Expand `tdd` with two test tiers (isolated unit tests and tiny pinned end-to-end fixtures), golden hashes vs floating-point tolerances, and importing production helpers for `float64` numerical equivalence tests; re-sync `docs/engineering/tdd.md`.

- [`deb6d4f`](https://github.com/ngodn/denny-skills/commit/deb6d4f19c9e61510e8d82c61e183cf96bc1cc3b) Thanks [@ngodn](https://github.com/ngodn)! - Add optimization and tuning hygiene to `testing-hypotheses` (anti-Goodhart guards, guardrail and shadow metrics, paired resident A/B baselines, and fixed/ratio/log search-space parameterization); re-sync `docs/engineering/testing-hypotheses.md`.

- [`5432c26`](https://github.com/ngodn/denny-skills/commit/5432c26d328c8937a87d95d9a972b375074929ea) Thanks [@ngodn](https://github.com/ngodn)! - Teach `ue-modding` to try verified game-window input and native screenshots before
  taking desktop focus. Document process/window validation, targeted input cleanup,
  gameplay readback, refill-cheat interference and weapon readiness checks.

- [`62623d5`](https://github.com/ngodn/denny-skills/commit/62623d509699c0c0a9e2fb0455a73ed3c1954206) Thanks [@ngodn](https://github.com/ngodn)! - `ue-modding`: add `CONTACT-MEASUREMENT.md` for measuring penetration between skinned surfaces across animations and body sliders: start from a library inside test, open-shell and back-surface traps, per-region attribution with temporary caps, deterministic ties, verify every speed-up against the full evaluator, coarse grid plus bisection for contact thresholds, and render caps.

- [`6a88937`](https://github.com/ngodn/denny-skills/commit/6a889378771964b3cb5c58f2378c6fa6e7652206) Thanks [@ngodn](https://github.com/ngodn)! - Revise `ue-modding` around verified game-specific toolchains. Add CUE4Parse patch
  preservation, Blender authoring, compatible Unreal editors, target-platform
  cooking and package readback. Replace unsupported blanket claims about missing
  editor/source access, hot reload, hook costs, reflection calls and secondary
  physics with scoped checks and primary-source references.

- [`4b099e2`](https://github.com/ngodn/denny-skills/commit/4b099e2740757c9f6d9e498a37ca904ee4b07272) Thanks [@ngodn](https://github.com/ngodn)! - `ue-modding`: new `GAME-UI.md` for adding rows, tabs and pages to a shipped game's own menus so they read as native: verify every reflected call against the live signature, learn per-instance settings and layout from the game's own widgets, refill rows the game rewrites, layout and navigation timing, confirm handled by the page, camera states that override view targets, cost, and proving cleanup. `GAME-CONTROL.md` gains driving menus through the game's own input entry points and testing on fresh data.

- [`eff008f`](https://github.com/ngodn/denny-skills/commit/eff008f2843e2c793bad8e0b5bd50cdbe1a2aac0) Thanks [@ngodn](https://github.com/ngodn)! - Teach `ue-modding` to diagnose a fitted body that trembles, stretches or appears to flip a knee during
  one gait: verify the gait, measure chain lengths, isolate the pose writer one owner at a time, check
  Control Rig and PBIK initialisation in UE 5.6.1, and verify ornament and hit-shape contact separately.

- [`9560530`](https://github.com/ngodn/denny-skills/commit/95605305199152382a330604893f5f899c2ee831) Thanks [@ngodn](https://github.com/ngodn)! - Teach `ue-modding` to trim shipped containers by import closure, move cooked assets to new paths
  with decoded parity checks, keep materials drawing after a game patch drops shared shaders (audit
  plus a same-permutation donor fallback), avoid the rootless Docker `/mnt` blind spot in containerised
  cooks, and build body shape sliders from transferred artist sculpts.

- [`62623d5`](https://github.com/ngodn/denny-skills/commit/62623d509699c0c0a9e2fb0455a73ed3c1954206) Thanks [@ngodn](https://github.com/ngodn)! - `ue-modding`: `ANIMATION.md` gains retargeting between rigs with different joint counts (idle joints from end-to-end chain mapping, sharing a bend along the chain with the chain end held, shoulder rhythm, wrist roll and twist bones, pose-or-mesh test), the order of work for a hand on another body (rest or grip, palm, fingers, per-point limits, deformer and clearance) and natural face curve strength. New `LIVE-TEST-WINDOWS.md` for unattended scripted game tests: offline rehearsal against the real mod code, readback after every action, preconditions so a test can fail, restore that keeps grown caches, captures that show the subject, install by hash with a rollback set. `TOOLCHAIN.md` gains finding the cook route that reproduces released bytes before adding to a shipped mesh, and bridges that drop array arguments silently.

- [`e9b135f`](https://github.com/ngodn/denny-skills/commit/e9b135fed29163285e2b79d53c58ae1115871766) Thanks [@ngodn](https://github.com/ngodn)! - Add artifact provenance and SHA-256 digest verification (pointing to `reproducible-runs`) and degenerate-output checks for metric gains to `verifying-claims`; re-sync `docs/engineering/verifying-claims.md`.

- [`cdc16e1`](https://github.com/ngodn/denny-skills/commit/cdc16e1402fe991573e755aea80fa8a62b084083) Thanks [@ngodn](https://github.com/ngodn)! - Add `video-mocap` to the `misc` bucket: monocular video to game animation, camera track and face curves on a local GPU, with the per-stage traps that cost reruns.

## 1.0.1

The first release of this fork. Version numbering restarts here: it is not a
continuation of the upstream project's line.

### Added

- Skills for producing deliverables: `office-docs` for generating Word, Excel and PowerPoint files in Python, `client-deliverables` for what belongs in something that leaves the building, `slide-decks` for building a deck through a design tool or by editing the file directly, and `diagrams` for architecture and network diagrams in mermaid.
- Skills for evidence: `verifying-claims` for knowing a thing is true before saying it, `testing-hypotheses` for telling a real effect from a small-sample accident, and `research-log` for keeping a long investigation from re-arguing settled ground.
- `releasing`, for commit and changelog conventions, the version-bump checklist, and portable Linux binaries.
- Platform references for tools this team works in daily: `device42`, `jsm-assets`, `forge-apps` and `cmdb-sync`.
- `acid-transactions`, a reference and review checklist for transactional integrity.
- Three skills in the `misc` bucket, installed by the link scripts but not shipped in the plugin: `linux-kernel-packaging`, `ue-modding` and `self-hosting`.
- A shared global rules file at `templates/CLAUDE.global.md`, installed alongside the skills, carrying the working habits that would otherwise be re-explained to every agent on every machine.
- Windows support: `scripts/link-skills.ps1` installs the same set using directory junctions, which need no admin rights.
- The installer keeps backups. Anything it replaces is copied into `backup/` inside your clone first, and the path is printed when it finishes. `--list-backups` shows what is there and `--restore <id>` puts one back.

### Changed

- The project is now `denny-skills`. `ask-matt` is `ask-denny` and `setup-matt-pocock-skills` is `setup-denny-skills`.
- Installation is a clone plus one script, on Linux, macOS and Windows. The Claude Code plugin remains available as an alternative route.
- `diagnosing-bugs` gained a layered-systems discipline for faults that span several independent layers.
- `domain-modeling` records a decision with its rejected alternative and the consequences accepted, not just the decision.

### Removed

- Newsletter and marketplace copy that belonged to the upstream project.
- Every em dash outside this changelog.

### Upgrading

Nothing to do if you are installing for the first time. If you were tracking this repo before the rebrand, re-clone rather than pull: the history was rewritten and your existing clone cannot fast-forward.

## Pre-fork history

Everything below is the release history of [mattpocock/skills](https://github.com/mattpocock/skills), kept for reference. Its version numbers belong to that project, and the pull request and commit links point there.

## 1.2.3

### Patch Changes

- [#779](https://github.com/mattpocock/skills/pull/779) [`efce423`](https://github.com/mattpocock/skills/commit/efce423018fc6468a3239621f1c1bcaacc723801) Thanks [@mattpocock](https://github.com/mattpocock)! - Make `diagnosing-bugs` redact secrets.

  - Add a **Redact** section to `SKILL.md`. The skill has the agent show commands, outputs and captured artifacts; the section makes redaction the first move on each — write `<REDACTED>`, build loops against env vars so the credential stays in the environment, and quote only the signal-carrying lines of a captured artifact.
  - The Phase 1 completion criterion said "paste the invocation and its output". It now says show it redacted, and Phase 1 asks the user for a **redacted** captured artifact.
  - Note in `scripts/hitl-loop.template.sh` that `capture` prints its value back to the terminal, so it takes observations while signing in stays a `step`.

- [#781](https://github.com/mattpocock/skills/pull/781) [`14bfbbd`](https://github.com/mattpocock/skills/commit/14bfbbd8654a8d2910299e1a004c19c1979687d8) Thanks [@mattpocock](https://github.com/mattpocock)! - Drop Claude Code's tool and agent-type names from the subagent-dispatch instructions in `code-review`, `codebase-design`, and `improve-codebase-architecture`, so the step is followable on Codex and other harnesses.

- [#783](https://github.com/mattpocock/skills/pull/783) [`c0fd1e9`](https://github.com/mattpocock/skills/commit/c0fd1e973e040347d424e09934099f1bd6c2dee0) Thanks [@mattpocock](https://github.com/mattpocock)! - wizard: remove the time estimate. The template drops `TOTAL_MINUTES` and the time-remaining display, `stage` takes a name only, and progress is counted in stages.

## 1.2.2

### Patch Changes

- [#766](https://github.com/mattpocock/skills/pull/766) [`4aaccb5`](https://github.com/mattpocock/skills/commit/4aaccb58d40559d7e3c59a029b2290ae5ba538de) Thanks [@mattpocock](https://github.com/mattpocock)! - Make `writing-for-agents` model-invokable in Codex again.

  - Drop `policy.allow_implicit_invocation: false` from `agents/openai.yaml`. Codex filtered the skill out of the model-visible skills list, so its description could not trigger it — only an explicit `$writing-for-agents` mention worked.
  - Update the stale `interface.display_name` and `interface.short_description`, which still named the old `writing-great-skills` skill.
  - Move the skill from the **User-invoked** list to the **Model-invoked** list in `README.md` and `skills/productivity/README.md`.

## 1.2.0

### Minor Changes

- [#551](https://github.com/mattpocock/skills/pull/551) [`697d4ce`](https://github.com/mattpocock/skills/commit/697d4ce9742da558fd1ba6697c8e9775e2e302dd) Thanks [@mattpocock](https://github.com/mattpocock)! - Add Codex metadata alongside each skill's Claude Code frontmatter so the set works in both harnesses without generated copies.

  - Add an `agents/openai.yaml` beside every `SKILL.md` with Codex UI metadata (`interface.display_name`, `interface.short_description`).
  - Mark every user-invoked skill with `policy.allow_implicit_invocation: false`, the Codex analog of `disable-model-invocation: true`, so Codex excludes it from implicit invocation while explicit `$skill` invocation still works.
  - Document the dual-harness invocation model in `.agents/invocation.md`, `CLAUDE.md`, and the promoted-bucket READMEs.
  - Add `AGENTS.md` as a symlink to `CLAUDE.md` so Codex reads the same repo instructions.

- [#593](https://github.com/mattpocock/skills/pull/593) [`0f2bdbd`](https://github.com/mattpocock/skills/commit/0f2bdbdb06220d2df3718b8f0483157c6c8a8600) Thanks [@mattpocock](https://github.com/mattpocock)! - Graduate **`to-questionnaire`** out of `in-progress/` into the **Productivity** bucket, so it ships in the plugin. It turns a decision you can't answer alone into a Markdown questionnaire for the one person who can — filled in async, or worked through together in a meeting.

  Its defining move is that it grills you about the **send**, not the subject: a normal grilling session interrogates the topic, which is exactly what you can't answer here, so the interview asks only who the questionnaire is going to and what you need back, then aims every question at the gap between the two.

  Now wired as a promoted skill — plugin entry, top-level + Productivity READMEs under **User-invoked**, a docs page at `docs/productivity/to-questionnaire.md`, and a Standalone route in `ask-matt` framing it as the inverse of `/grill-me` (mine someone else, not yourself).

- [#680](https://github.com/mattpocock/skills/pull/680) [`b3376f8`](https://github.com/mattpocock/skills/commit/b3376f8d39848dd08572ec2667da4739a67c8c04) Thanks [@mattpocock](https://github.com/mattpocock)! - Graduate **`wizard`** out of `in-progress/` into the **Engineering** bucket, so it ships in the plugin — and make it model-invoked. It generates an interactive bash script that walks a human through a manual procedure — third-party setup, a one-off migration, an A→B state transition — opening each URL, saying what to click, capturing the values, and writing them into `.env` files and GitHub Actions secrets.

  The delightful UX is pre-solved by the bundled `template.sh` (progress with time-remaining, confirmation gates, cross-platform URL opening including WSL, hidden secret entry, idempotent `.env` upserts, `gh secret`/`gh variable` writes with graceful degradation, closing skip summary). Everything above the `STAGES` marker is a fixed library that's never hand-edited — the skill's job is only to scope the procedure and author its **stages**.

  Engineering rather than Productivity: it reads `.env*`, `docker-compose*`, framework config and every `secrets.*`/`vars.*` reference in `.github/workflows/` to scope itself, writes CI secrets, and verifies its output with `bash -n` and `shellcheck`.

  Because it is model-invoked, the agent can reach for it the moment it hits a step only a human can perform, instead of dumping numbered instructions into the chat and hoping you follow them. Typing `/wizard` works exactly as before — model-invocation only ever _adds_ the agent's reach. The description is written as the pointer that decides when it fires: what it produces, four trigger branches (provisioning infrastructure, setting up credentials or CI secrets, walking an unfamiliar third-party dashboard, a one-off migration or cutover), and an explicit non-trigger — don't invoke it for steps the agent can perform itself. Work an agent can do, an agent should do; the wizard is for the clicks, approvals and dashboard trips you would not hand to one. The stage-list confirmation before a line is written now doubles as the proposal when the agent fires it mid-build.

  Now wired as a promoted skill — plugin entry, top-level + Engineering READMEs under **Model-invoked**, a docs page at `docs/engineering/wizard.md`, and a Standalone route in `ask-matt` for the steps only a human can take. Model-invocation also puts it out of the reach of [#693](https://github.com/mattpocock/skills/issues/693), which drops user-invoked skills from the listing on Claude's desktop and web surfaces.

- [#763](https://github.com/mattpocock/skills/pull/763) [`77d207e`](https://github.com/mattpocock/skills/commit/77d207ef03219cc603e2832e1159cbdd1c91818e) Thanks [@mattpocock](https://github.com/mattpocock)! - Reshape the **`prototype`** skill around two ideas: the demo is **a single shareable HTML file**, and the prototype is **a primary source**.

  The logic branch now produces one self-contained file (plain HTML/CSS/JS, no build, no server) instead of a terminal app — a non-developer can open it by double-click and drive it in their own domain language: a labelled state panel, always-available free-play buttons, and a set of tabbed **guided walkthroughs**, each a scenario with the ordered buttons to press underneath it. The portable pure-logic module still lifts into the real code; the HTML shell is the throwaway.

  Throwaway no longer means deleted. Rather than being removed once it has answered its question, the prototype is captured as runnable evidence on a throwaway branch (`prototype/<name>`) out of main, with a context pointer to it left on the implementation issue — so the main branch keeps only the validated decision while the exploration stays findable. The answer (verdict + question) is still captured durably in an issue/ADR/commit.

- [#536](https://github.com/mattpocock/skills/pull/536) [`42a5b70`](https://github.com/mattpocock/skills/commit/42a5b70fcacc7baff1977b13f3919fb2f63af14e) Thanks [@mattpocock](https://github.com/mattpocock)! - Ship the skill set as a native **Claude Code plugin**, listed in Claude Code's official marketplace. You can now subscribe to the promoted skills as a managed, read-only bundle instead of copying editable files:

  ```bash
  claude plugins install mattpocock-skills
  ```

  Or, from inside a session:

  ```
  /plugin install mattpocock-skills
  ```

  There is no marketplace to add first — the official marketplace is configured by default.

  `.claude-plugin/plugin.json` carries the full plugin metadata (version, description, author, license, keywords) and the explicit list of promoted skills. `skills.sh` remains the universal installer (and the path for Codex and other harnesses today); a native Codex plugin is deferred — see `.agents/adr/0002-ship-as-a-claude-code-plugin.md` for why.

- [#751](https://github.com/mattpocock/skills/pull/751) [`355fa74`](https://github.com/mattpocock/skills/commit/355fa7420b418af838998f7ec4365ceda1c8dfcc) Thanks [@mattpocock](https://github.com/mattpocock)! - Add **`wait-what`** — a one-word corrective for model verbosity. Type it the moment a message doesn't land, and the agent re-pitches it: a little context, ASD-STE100 Simplified Technical English, and the ubiquitous language from your `CONTEXT.md`. User-invoked, three lines long.

  The mechanism is the name. Concision skills fail by growing — a 400-line skill still leaves the model verbose — so this one is a single precise leading word and nothing else. Names that describe the _output_ (`/tldr`, `/no-fluff`) make the model clip words and lose you further; naming the _listener's_ state asks for both halves at once, fewer words **and** the context you were missing. It also reuses the leading words already in your global `CLAUDE.md`, so the skill, `CLAUDE.md` and every `CONTEXT.md` reach for the same tokens.

  It repairs one message; it doesn't prevent the next one. The cure for jargon is a shared language built upfront with `/grill-with-docs`; this is what you reach for when you don't have one yet.

- [#763](https://github.com/mattpocock/skills/pull/763) [`77d207e`](https://github.com/mattpocock/skills/commit/77d207ef03219cc603e2832e1159cbdd1c91818e) Thanks [@mattpocock](https://github.com/mattpocock)! - Name the `/wayfinder` unit a **decision ticket**, and burn research tickets down with subagents.

  People kept reading a wayfinder ticket as an ordinary _implementation_ ticket — a slice of a build to execute — when wayfinder uses them as **decision tickets**: questions whose resolution is a decision. The skill description and its opening line now introduce the term (and say what makes it one), with the `ask-matt` / engineering README blurbs and the docs page matching — while "ticket" stays the everyday word once the term is established. `CONTEXT.md` records **Decision ticket** as a domain term, so the "avoid: ticket" guidance no longer contradicts wayfinder's deliberate use of the word.

  Research tickets are no longer parked for a separately-launched session. Research stays a real ticket type — it's a genuine shared blocker that downstream decisions hang on, and that dependency is exactly what the frontier's blocking edges exist to render. What changes is how it's resolved: because research is AFK, charting doesn't stop and read it. After creating the tickets, the charting session fires a `/research` subagent for each research ticket to burn it down in parallel, capturing the findings on a throwaway `research/<name>` branch with a context pointer. Research tickets are the one exception to _one ticket per session_.

- [#763](https://github.com/mattpocock/skills/pull/763) [`77d207e`](https://github.com/mattpocock/skills/commit/77d207ef03219cc603e2832e1159cbdd1c91818e) Thanks [@mattpocock](https://github.com/mattpocock)! - **Breaking:** rename **`writing-great-skills`** → **`writing-for-agents`**, restructure it, and add a new leading word.

  The reference now covers any document an agent consumes — skills, `AGENTS.md` / `CLAUDE.md`, docs reached by a pointer — not just skills. `GLOSSARY.md` is merged into `SKILL.md` (one authoritative treatment per term; the `_Avoid_` synonym lists and the standalone Predictability definition are gone); the skill-only mechanics (frontmatter, model- vs user-invoked, router skills, the invocation cut of splitting) are disclosed to a new `SKILL-MECHANICS.md`. The skill is now **model-invoked**: it fires when creating or editing skills or modifying `AGENTS.md`/`CLAUDE.md`. `ask-matt`'s pointer updated. Reinstall under the new name; the old name is gone (no alias).

  The pruning section gains **cache**. Single source of truth now reaches past the document into the environment — `package.json` scripts, config files, directory layout, `--help` output are themselves authoritative, so a doc that restates them is a cache of a lookup, earning its load only when the lookup is expensive. The positive target: cache what the agent cannot find by looking (unwritten conventions, the reason behind a choice, gotchas no config confesses), and leave one-file, one-command lookups to the environment, where they cannot go stale.

- [#533](https://github.com/mattpocock/skills/pull/533) [`45afd80`](https://github.com/mattpocock/skills/commit/45afd8074a8b7de5fe073845d080fa9dd6c429fa) Thanks [@mattpocock](https://github.com/mattpocock)! - Add a YAGNI scoping filter to the **`improve-codebase-architecture`** skill's Explore step. Instead of scanning the whole repo evenly, it now scopes to where change is actually landing: if you name a direction it takes it, otherwise it reads the last ~20 commit messages to bias exploration toward actively-developed paths. A deepening opportunity in code nobody touches is a refactor you'll never cash in — the leverage only pays off where you keep editing — so the report stops tidying dormant corners of the repo.

### Patch Changes

- [#763](https://github.com/mattpocock/skills/pull/763) [`77d207e`](https://github.com/mattpocock/skills/commit/77d207ef03219cc603e2832e1159cbdd1c91818e) Thanks [@mattpocock](https://github.com/mattpocock)! - Sharpen `/ask-matt` — the router now covers phase boundaries, the two wayfinder mistakes, and two skills it never mentioned.

  **Phase boundaries.** A **phase** is a chunk of work inside a session — the grilling, the implementation, the QA — and the boundary between two of them is where you decide what to do with the context you've built. The two-bullet `Crossing sessions` section is replaced by a decision tree carrying all five options in order (**continue**, `/clear`, `/handoff`, **subagent**, `/compact`), with the reasoning disclosed in a new `PHASE-BOUNDARIES.md`. Three fixes come with it:

  - **`/handoff` was oversold.** It read as the general bridge between context windows. It's narrow: you need it only when something has to _travel_ — a new harness, a new directory, a colleague, or a side task forked mid-phase. What it buys is portability.
  - **`/compact` is the default, not the first reach.** It sits at the bottom of the tree, after the four cheaper or more precise questions above it. Starting there produces a session that's confidently wrong about whatever the summary flattened.
  - **Two branches were missing entirely.** **Continue** is the one to rule out first — it's the only move that keeps the conversation as a primary source rather than a summary of one — and a **subagent** handles anything scoped tightly enough to run AFK.

  Context hygiene's escape hatch now says `/compact` rather than `/handoff` (same harness, same directory, at a boundary — the handoff clause doesn't apply), and the smart zone figure is updated from ~120k to ~150k tokens.

  **Wayfinder routing.** The two mistakes people most often make with the heaviest, most cognitively demanding flow:

  - **Over-reaching for it.** It's slower and denser than a single grill, so it's flagged as the heaviest flow and reserved for the idea that genuinely won't fit one session — a well-scoped feature belongs on `/grill-with-docs`, not here.
  - **Losing the way at the handoff.** When the map clears, wayfinder hands off, it doesn't build: merge onto the main flow at `/to-spec` (which collapses the map's linked decisions into a buildable plan) rather than looping the map straight into `/implement`. Straight-to-`/implement` is only for efforts that turned out genuinely small.

  **Missing routes.** `/grilling` and `/resolving-merge-conflicts` were absent from the router altogether and are now in it, and `grill-me` splits from `grill-with-docs` on whether you are in a working directory.

- [#502](https://github.com/mattpocock/skills/pull/502) [`44eed54`](https://github.com/mattpocock/skills/commit/44eed545186ffd0263e8004867750b80cfddd215) Thanks [@mattpocock](https://github.com/mattpocock)! - Make `/setup-matt-pocock-skills` friendlier and align the local-markdown tracker with the current spec.

  - **Triage labels** are now asked about only when the `triage` skill is installed, and then as a single recommended-yes question ("keep the default triage labels?") instead of an override interrogation. When `triage` isn't installed, the section — and `docs/agents/triage-labels.md` — are skipped.
  - **External PRs as a request surface** is no longer a setup question. The GitHub/GitLab templates still carry the flag, defaulted off; a user can flip it in `docs/agents/issue-tracker.md` later.
  - **Domain docs** default to single-context without asking; multi-context is only offered when the repo shows monorepo signals.
  - **Local-markdown tickets** are now one file per ticket under `.scratch/<feature>/issues/<NN>-<slug>.md` — never a single combined `tickets.md`. `/to-tickets` and the local issue-tracker template now agree, and the spec file is `spec.md` (not `PRD.md`) to match `/to-spec`.

  Docs pages for `setup-matt-pocock-skills` and `to-tickets` re-synced.

- [#532](https://github.com/mattpocock/skills/pull/532) [`170ad48`](https://github.com/mattpocock/skills/commit/170ad48655825783d0193e850e31a9aac957bb95) Thanks [@mattpocock](https://github.com/mattpocock)! - Reword **`grilling`** for general use. Its description and body no longer scope the interview to a software plan: "this plan" → "this", "enact the plan" → "act on it", and "exploring the codebase" → "exploring the environment". The technique is unchanged; it now reads as a stress-test of any plan, decision, or idea.

- [#593](https://github.com/mattpocock/skills/pull/593) [`a4b2009`](https://github.com/mattpocock/skills/commit/a4b2009a1a3ac9575506c10b4c84f08f9bba7a38) Thanks [@mattpocock](https://github.com/mattpocock)! - Rework **`grilling`** from one-question-at-a-time to round-by-round. It now maps the decision tree and asks the whole **frontier** — every question whose prerequisites are already settled — in a single numbered round, then recomputes the frontier from the user's answers and asks the next round. Same 13 questions land in ~3 rounds instead of 13. Facts the environment can answer are dispatched to background sub-agents so research never blocks the round: only questions downstream of a running exploration wait for it. The session ends when the frontier is empty.

  Every question in a round is emitted in one fixed shape — `❓ **Q1** - **<title>**`, then the body (prose or multiple choices), then the recommendation on its own `➡️` line. A round reads as a scannable numbered list with each recommendation visually separated from the question, so you can answer by number instead of quoting questions back.

  `grill-me`, `grill-with-docs` and `triage` run the frontier a round at a time as well — `triage`'s grill step and `grilling`'s Codex `short_description` now say so instead of describing the old rhythm. The opt-out for one-question-at-a-time (a line in your global `CLAUDE.md`) is unchanged.

- [#752](https://github.com/mattpocock/skills/pull/752) [`c66bdee`](https://github.com/mattpocock/skills/commit/c66bdeeee002d81e3f8b21403c07f9a0d7bea6da) Thanks [@mattpocock](https://github.com/mattpocock)! - Remove six skills from the repo. None of them was in the Claude Code plugin, but all six were installable through [skills.sh](https://skills.sh/mattpocock/skills), which serves every skill in the repo — so this is what leaves that listing, and where each one went.

  Four retired skills, each already absorbed by a skill that does the job better:

  - **`ubiquitous-language`** → **`/domain-modeling`**, which builds and maintains the whole domain model rather than dumping a glossary from one conversation.
  - **`design-an-interface`** → **`/codebase-design`**. Nothing is lost: the "design it twice" technique — parallel sub-agents generating radically different designs, from Ousterhout — ships inside that skill as `DESIGN-IT-TWICE.md`.
  - **`qa`** → **`/triage`** and **`/to-tickets`**.
  - **`request-refactor-plan`** → **`/to-spec`** and **`/improve-codebase-architecture`**.

  And two that were only ever mine — tied to my own machine and never meant for anyone else. The `personal/` bucket goes with them:

  - **`edit-article`**
  - **`obsidian-vault`**, which hardcoded a path to my own Obsidian vault.

  `skills/deprecated/` stays as a bucket, now empty. `skills/in-progress/` is unchanged and is now described for what it actually is: a beta channel, published on purpose, installable one skill at a time through skills.sh.

- [#734](https://github.com/mattpocock/skills/pull/734) [`a2f9333`](https://github.com/mattpocock/skills/commit/a2f9333669ff53db762c87ecda5a15442060a3be) Thanks [@mattpocock](https://github.com/mattpocock)! - Finish the `to-prd` → `to-spec` rename: "spec" is now the only term in the shipped text.

  - **`to-spec`** no longer opens with "you may know this document as a PRD" — the parenthetical is dropped from the skill and its docs page. The local-markdown tracker template drops the same hedge.
  - **`code-review`** talks about the originating issue/spec rather than issue/PRD, in its frontmatter description, its two-axis summary, and the spec-source search order. Both READMEs re-synced.
  - **The GitHub and GitLab tracker templates** now say "Issues and specs for this repo live as GitHub/GitLab issues" — they had been left on "PRDs" when the local template was updated, so the stale term propagated into every repo they were written into.
  - **`docs/engineering/research.md`** pointed at `https://aihero.dev/skills-to-prd`, a dead slug for the renamed skill; it now links `to-spec` like the other nineteen docs pages do.

  The CHANGELOG and existing changesets still name PRDs where they document the rename itself, which is correct.

## 1.1.0

### Minor Changes

- [#406](https://github.com/mattpocock/skills/pull/406) [`930a450`](https://github.com/mattpocock/skills/commit/930a450089f77a49af09001d955db8452a4b867d) Thanks [@mattpocock](https://github.com/mattpocock)! - Bring the **`ask-matt`** router up to date with the full skill set. It now maps five skills it was missing: **`tdd`** (woven into the main flow as the red-green engine `implement` drives), **`diagnosing-bugs`** (a new "Something's broken" on-ramp — there was previously no route for a bug), **`domain-modeling`** and **`codebase-design`** (a new "Vocabulary underneath" section), and **`grilling`** (the shared interview primitive). `prototype` is fleshed out as a standalone and the description broadens from "user-invoked skills" to "the skills". A maintenance rule is added to `CLAUDE.md` so any future skill add/rename/remove or flow change triggers an `ask-matt` re-check, beside the existing docs-page re-sync rule.

- [#464](https://github.com/mattpocock/skills/pull/464) [`639df6e`](https://github.com/mattpocock/skills/commit/639df6e7386dfddc739b2aecdeff37a876f2483b) Thanks [@mattpocock](https://github.com/mattpocock)! - Promote and harden **`code-review`**. The in-progress **`review`** skill is renamed to **`code-review`** and moved from `in-progress/` into `engineering/`: it now ships in the plugin, is listed in the top-level and Engineering READMEs (Model-invoked), and has a docs page at `docs/engineering/code-review.md`. The `/implement` skill and docs point at `/code-review`.

  It also gains an always-on **Fowler smell baseline** on its Standards axis — a curated ~12 high-signal "Bad Smells in Code" (Mysterious Name, Duplicated Code, Feature Envy, Data Clumps, Primitive Obsession, Repeated Switches, Shotgun Surgery, Divergent Change, Speculative Generality, Message Chains, Middle Man, Refused Bequest) inlined into `SKILL.md` as a fixed baseline alongside whatever the repo documents, not a new third axis. Two binding rules keep it safe: a documented repo standard overrides the baseline, and every smell is reported as a judgement call, never a hard violation.

- [#464](https://github.com/mattpocock/skills/pull/464) [`639df6e`](https://github.com/mattpocock/skills/commit/639df6e7386dfddc739b2aecdeff37a876f2483b) Thanks [@mattpocock](https://github.com/mattpocock)! - Sharpen **`grilling`** on two fronts.

  **A confirmation gate.** The agent won't enact the plan until you confirm the shared understanding has been reached — turning the skill's existing "shared understanding" completion criterion into an explicit stop-gate. The `description` also recruits the pretrained **`grill`** leading word ("Grill the user relentlessly") to sharpen invocation, and the docs page is re-synced.

  **Facts vs. decisions.** Grilling now splits _facts_ (look them up — explore the codebase) from _decisions_ (put each one to the human and wait for their answer). The old blanket line — "if a question can be answered by exploring the codebase, explore the codebase instead" — was written for the live-human case, but once another skill runs grilling inside a resolve-the-ticket frame it read as license to answer _decisions_ autonomously too. Separating the two keeps a grilling agent from racing ahead and answering its own questions.

- [#463](https://github.com/mattpocock/skills/pull/463) [`af6d692`](https://github.com/mattpocock/skills/commit/af6d6922c3e2b5288eef155346cbe319e4ed3bd0) Thanks [@mattpocock](https://github.com/mattpocock)! - Add two adjacent Steering failure modes to **`writing-great-skills`**, both about how language you think of as "off" still steers the agent. **Negation** — the _elephant_ — is steering by prohibition: naming what _not_ to do drags the forbidden behaviour into context and makes it _more_ available, not less (_don't think of an elephant_), so the cure is to prompt the **positive**. **Negative Space** — the void — is blindness to the steering done by what you leave _out_: every decision a skill declines is delegated to the agent's priors rather than left neutral, so the cure is to read a draft for its silences and decide each omission deliberately (fill it, or leave it open as a real **branch**). Kept as two entries, not one — they carry different diagnostics and different cures — each a full `GLOSSARY.md` entry plus a `SKILL.md` failure-mode bullet, matching how every other failure mode is carried.

- [`850873c`](https://github.com/mattpocock/skills/commit/850873cd73d5f81826ebf512ad35d2b1e113001f) Thanks [@mattpocock](https://github.com/mattpocock)! - Make the **`prototype`** skill model-invoked, so the agent can reach for it autonomously (and other skills can too). Its description is rewritten around the leading word _prototype_ — throwaway code that answers a design question — with one trigger per branch (state/logic sanity-check, or UI exploration).

- [#409](https://github.com/mattpocock/skills/pull/409) [`0d74d01`](https://github.com/mattpocock/skills/commit/0d74d01cbc64ca27778a49b38599f70c534e76a0) Thanks [@mattpocock](https://github.com/mattpocock)! - Add the **`research`** skill — a small, model-invoked skill that spins up a **background agent** to investigate a question against **primary sources** (official docs, source code, specs, first-party APIs), then leaves a single cited Markdown file wherever the repo keeps such notes. It's delegable reading legwork: you keep working while it reads, and get back a document to grill, plan, or design against. Listed in the top-level and Engineering READMEs (Model-invoked), added to `.claude-plugin/plugin.json`, given a docs page at `docs/engineering/research.md`, and routed as a Standalone in `ask-matt`.

- [#469](https://github.com/mattpocock/skills/pull/469) [`a0329ba`](https://github.com/mattpocock/skills/commit/a0329ba95751f58566ed7ab484475917a68f1629) Thanks [@mattpocock](https://github.com/mattpocock)! - Split the **`to-issues`** skill into a lean **Process** and a **Reference** section, and teach it to handle a **wide refactor** — a single mechanical change (like renaming a column) whose **blast radius** fans across the whole codebase, breaking thousands of call sites at once so no vertical slice can land green. The drafting step now points at two co-located reference blocks: the **Vertical slice rules** for ordinary tracer bullets, and **Wide refactors**, which slices the change by **expand–contract** (expand the new form beside the old, migrate call sites in batches sized by blast radius, then contract the old form away) so CI stays green batch to batch — or, when it can't, only at a final integrate-and-verify issue. The issue body template moves into Reference too.

- [#464](https://github.com/mattpocock/skills/pull/464) [`386d4ff`](https://github.com/mattpocock/skills/commit/386d4ff719a7c420ad1454232d0436b01f1b8c17) Thanks [@mattpocock](https://github.com/mattpocock)! - Unify the planning skills. **`to-prd` is renamed to `to-spec`** — "spec" is now the single through-line term (it still opens with "you may know this document as a PRD" for discoverability). **`to-plan` and `to-issues` are merged into one `to-tickets` skill, and `to-issues` is deleted.**

  `to-tickets` breaks a plan, spec, or conversation into a set of **tickets** — tracer-bullet vertical slices, each declaring its **blocking edges**. That one artifact reads two ways depending on the tracker `/setup-matt-pocock-skills` configured: a **local file** (`tickets.md`) writes the edges as text and you work it top-to-bottom by hand; a **real tracker** writes them as native blocking links, so any ticket whose blockers are done is on the frontier and several agents can run at once. The edges live in the ticket either way — the medium only decides whether anything acts on them in parallel.

  Publishing prefers the tracker's **native sub-issues** for parent → slice and **native blocking edges** for `Blocked by` where the tracker supports them, keeping the `## Parent` / `## Blocked by` body sections as the fallback. The "What to build" template points at where a `/prototype`'s code lives rather than inlining a snippet from it.

  `ask-matt`'s main flow now routes `idea → /to-spec → /to-tickets → /implement`, and there are human-facing docs pages at `docs/engineering/to-spec.md` and `docs/engineering/to-tickets.md`.

- [#464](https://github.com/mattpocock/skills/pull/464) [`0557d57`](https://github.com/mattpocock/skills/commit/0557d57579d9b3d39839fdaf8d4a6542b17539ce) Thanks [@mattpocock](https://github.com/mattpocock)! - Settle wayfinder's place in the docs as a **situational on-ramp**, not the new main entry flow — the grill-led _idea → ship_ chain stays the front door (crowning wayfinder as the default spine is a v2-sized move, not a 1.1). The **`ask-matt`** router now names wayfinder's concrete triggers — a greenfield project or a huge feature build, too big for one session — and the two grill front doors (**`grill-me`**, **`grill-with-docs`**) signpost _up_ to wayfinder for the effort that's too big to hold in one session, so the on-ramp is discoverable from where a reader actually starts.

- [#464](https://github.com/mattpocock/skills/pull/464) [`639df6e`](https://github.com/mattpocock/skills/commit/639df6e7386dfddc739b2aecdeff37a876f2483b) Thanks [@mattpocock](https://github.com/mattpocock)! - Graduate and reframe **`wayfinder`** — the skill for planning a huge chunk of work, more than one agent session can hold. It moves out of `in-progress/` into `engineering/` (plugin entry, top-level + Engineering READMEs under **User-invoked**, a docs page at `docs/engineering/wayfinder.md`, and a route in `ask-matt`), landing as a mature skill. The rename and reframe that got it there:

  - **`decision-mapping` is renamed to `wayfinder`**, invoked as `/wayfinder`. "Decision map" was jargony and inaccurate — only one ticket type is actually a decision. The reframe charts a route through a foggy problem instead, giving one coherent leading-word frame — **fog of war**, **frontier**, **the map** — rather than an invented term layered on top.
  - **Destination as the leading word.** Wayfinding finds the _way_ to a destination; it doesn't charge at building it. Naming the destination is the first act of charting — it fixes the scope and shapes every ticket — so the map gains a `## Destination` field every session orients to, and triage pins it before any ticket exists.
  - **Plan, don't do.** The map produces **decisions, not deliverables**; it's done when nothing is left to decide before someone builds the thing. An effort can override this in its Notes.
  - **The map is an index, not a store.** A decision lives in exactly one place — its ticket — so the map only gists and links, never restates; graduating fog into a ticket clears the graduated patch so nothing lingers in two places.
  - **Collaborative by default.** The map moves off a local Markdown file onto the repo's issue tracker: a single `wayfinder:map` issue whose tickets are its child issues — one shared URL the team can watch. Sessions load the map at low resolution and zoom into tickets on demand. Wayfinder stays tracker-agnostic (GitHub, GitLab, local-markdown) behind a pointer in `docs/agents/issue-tracker.md`, and `setup-matt-pocock-skills` seeds the "Wayfinding operations" section.
  - **Claim by assignment, not a label.** A session claims a ticket by assigning it to the driving dev — the assignee _is_ the claim — freeing the label vocabulary to `wayfinder:<type>` alone.
  - **Native blocking.** Blocking prefers the tracker's native dependency relationship, which renders the frontier visually in the tracker's own UI so the human sees what's takeable without opening the map. GitHub and GitLab templates spell out the native recipe, with a body-convention fallback.
  - **Fog vs. out of scope, split.** Two plainly-named map sections — `## Not yet specified` (in-scope fog that graduates as the frontier advances) and `## Out of scope` (work ruled beyond the destination, closed, never graduating) — so beyond-destination work no longer reads as takeable frontier.
  - **A fourth `task` ticket type.** For literal manual work that blocks a decision (provisioning access, moving data, signing up for a service) — the one type that _does_ rather than decides, earning its place by unblocking a decision.
  - **HITL / AFK ticket classification.** Every ticket type is **HITL** (human in the loop — grilling, prototype) or **AFK** (agent alone — research; task is either). A HITL ticket only resolves through the live exchange, so "wait for the human" falls out of the label — a grilling agent that answers its own questions has, by definition, broken HITL. (This fixes students' reports of `/wayfinder` grilling _itself_ instead of the human.)
  - **No-fog early exit restored.** If the opening breadth-first grilling surfaces no fog, the journey is small enough for one session — so it stops and asks how you'd like to proceed rather than building a map nobody needs.

### Patch Changes

- [#464](https://github.com/mattpocock/skills/pull/464) [`639df6e`](https://github.com/mattpocock/skills/commit/639df6e7386dfddc739b2aecdeff37a876f2483b) Thanks [@mattpocock](https://github.com/mattpocock)! - Reshape **`tdd`** into a reference-only skill and add a missing anti-pattern.

  **Reference-only.** The red → green → refactor loop is anchored by leading words the model already holds, so the step-by-step Workflow was largely restating the loop. Dropped the Workflow and per-cycle checklist; folded their one durable idea — vertical slices / tracer bullets — into the Anti-patterns section and a short Rules-of-the-loop list. Introduced **seam** as the leading word for where tests go: test only at pre-agreed seams, confirmed with the user before any test is written. Also dropped the refactor stage — TDD is now red → green; refactoring belongs to the review stage, so the refactor rule and `refactoring.md` moved out (its home is `code-review`).

  **Tautological tests.** Added the tautological-test anti-pattern: a test whose assertion is recomputed the way the code computes it passes by construction and gives zero confidence — distinct from the implementation-coupling anti-pattern already covered. Added as a peer at the same sites: a Philosophy principle (expected values must come from an independent source of truth), a checklist gate, and a BAD/GOOD example pair in `tests.md`.

- [`e00eadb`](https://github.com/mattpocock/skills/commit/e00eadb4bb32c3d5a631ead1a5ed5d6a7c5f74e2) Thanks [@mattpocock](https://github.com/mattpocock)! - Extend the **`triage`** skill to triage external pull requests, treating a PR as an issue with attached code that runs through the same roles and state machine. PRs flow inline alongside issues (gated by a per-repo setup toggle), discovery surfaces only external PRs, the bug-only "reproduce" step is generalized into a single "verify the claim" step, and a redundancy check resolves already-implemented requests to `wontfix` without polluting the out-of-scope knowledge base. `setup-matt-pocock-skills` gains the PRs-as-a-request-surface toggle for GitHub/GitLab.

- [#472](https://github.com/mattpocock/skills/pull/472) [`d869d45`](https://github.com/mattpocock/skills/commit/d869d45afc32beab1c2d1350f8de5e81589512cd) Thanks [@mattpocock](https://github.com/mattpocock)! - Fix **`wayfinder`** hardcoding the issue-tracker doc path, which broke the indirection the rest of the suite relies on.

  `to-issues`, `to-prd`, and `triage` never name a path — they resolve the tracker through the `### Issue tracker` block that `setup-matt-pocock-skills` writes into `CLAUDE.md` / `AGENTS.md`, which points at the tracker doc wherever it lives. Wayfinder instead pinned the literal `docs/agents/issue-tracker.md`, so in a repo that keeps its agent docs elsewhere it silently fell back to the local-markdown tracker — even one whose `CLAUDE.md` clearly declares GitHub issues. It now resolves the doc via that same pointer and reads its "Wayfinding operations" section by name, keeping the indirection consistent across the suite.

## 1.0.1

### Patch Changes

- [`d20ee26`](https://github.com/mattpocock/skills/commit/d20ee2684e2a9442698ac3c1e0f2c5b68c4cf296) Thanks [@mattpocock](https://github.com/mattpocock)! - Make the **`teach`** skill reuse-first. Lessons are now built from reusable **components** in `./assets/` — stylesheets, quiz widgets, simulators, diagram helpers. Reuse is the default: the agent reads `./assets/` before authoring a lesson, builds from what's there, and extracts anything new and reusable into a component rather than inlining it.

## 1.0.0

### Major Changes

- [`47bde84`](https://github.com/mattpocock/skills/commit/47bde84da032afb2e5058f997f3bbca47d321dbd) Thanks [@mattpocock](https://github.com/mattpocock)! - Add the **`ask-matt`** skill — a user-invoked router that points you at the right skill or flow for your situation.

  **Breaking:** `ask-matt` routes over the other user-invoked skills in this repo, so it expects them to be installed.

- [`47bde84`](https://github.com/mattpocock/skills/commit/47bde84da032afb2e5058f997f3bbca47d321dbd) Thanks [@mattpocock](https://github.com/mattpocock)! - Add the shared design skills and rewire existing skills onto them.

  - New **`codebase-design`** skill — the deep-module vocabulary (module, interface, depth, seam, adapter) and the principles for putting a lot of behaviour behind a small interface. The language that previously lived in `improve-codebase-architecture/LANGUAGE.md` now lives here, generalized for reuse across skills.
  - New **`domain-modeling`** skill — actively build and sharpen a project's domain model, stress-testing terms against the glossary and keeping `CONTEXT.md` and ADRs current.
  - `improve-codebase-architecture` now draws its architecture vocabulary from `/codebase-design` and its domain model from `/domain-modeling`.
  - `tdd` now leans on `/codebase-design` for interface-design guidance — its inline `deep-modules.md` / `interface-design.md` notes were removed in favour of the shared skill.
  - `grill-with-docs` now builds the domain model inline via `/domain-modeling`.

  **Breaking:** these skills now depend on the new `codebase-design` / `domain-modeling` skills, so you must install them too.

- [`47bde84`](https://github.com/mattpocock/skills/commit/47bde84da032afb2e5058f997f3bbca47d321dbd) Thanks [@mattpocock](https://github.com/mattpocock)! - Remove the **`caveman`** and **`zoom-out`** skills.

  - `caveman` was a duplicate of another skill I was testing and was never meant to be public.
  - `zoom-out` went unused in practice, so it's been removed from the repo.

  **Breaking:** both skills have been removed.

- [`47bde84`](https://github.com/mattpocock/skills/commit/47bde84da032afb2e5058f997f3bbca47d321dbd) Thanks [@mattpocock](https://github.com/mattpocock)! - Rename the **`diagnose`** skill to **`diagnosing-bugs`**.

  **Breaking:** invoke it as `/diagnosing-bugs` — the old `/diagnose` name no longer exists.

- [`47bde84`](https://github.com/mattpocock/skills/commit/47bde84da032afb2e5058f997f3bbca47d321dbd) Thanks [@mattpocock](https://github.com/mattpocock)! - Replace **`write-a-skill`** with **`writing-great-skills`**.

  - Removed `write-a-skill`.
  - Added `writing-great-skills` (plus its `GLOSSARY.md`) — a reference for writing and editing skills well: the vocabulary and principles that make a skill predictable, hunting no-ops down to the sentence level.
  - Exposed `grilling` as a model-invoked skill — the reusable interview loop behind `grill-me` and `grill-with-docs`.

  **Breaking:** `write-a-skill` has been removed; use `writing-great-skills` instead.

### Minor Changes

- [`47bde84`](https://github.com/mattpocock/skills/commit/47bde84da032afb2e5058f997f3bbca47d321dbd) Thanks [@mattpocock](https://github.com/mattpocock)! - Add the **`resolving-merge-conflicts`** skill — a loop for resolving an in-progress git merge or rebase conflict. Standalone, with no dependencies on other skills.

- [`47bde84`](https://github.com/mattpocock/skills/commit/47bde84da032afb2e5058f997f3bbca47d321dbd) Thanks [@mattpocock](https://github.com/mattpocock)! - Rename the skill taxonomy from **Commands / Skills** to **User-invoked / Model-invoked** across the docs, and add `docs/invocation.md` defining the split: user-invoked skills are reachable only when you type them and exist to orchestrate; model-invoked skills can also be reached automatically when the task fits. A user-invoked skill may invoke model-invoked skills, but never another user-invoked one.

### Patch Changes

- [`47bde84`](https://github.com/mattpocock/skills/commit/47bde84da032afb2e5058f997f3bbca47d321dbd) Thanks [@mattpocock](https://github.com/mattpocock)! - Tighten the **`review`** skill: fail-fast ref check, single-sourced rules, and no-op cuts.
