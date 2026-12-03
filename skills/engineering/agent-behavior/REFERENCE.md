# Agent Behavior Reference

Detailed reference for `scripts/behavior_score.py`, marker datasets, prompt sets, and harness transcript schemas.

## Scorers

### Text normalization and keyword rate

Before matching any marker, `normalize_text()` applies four deterministic transforms (matching the normalization pattern of a Python ML behavior-tuning CLI we studied):

1. Lowercase the response.
2. Remove `*` characters so markdown emphasis (such as `I *will not*`) cannot evade matching.
3. Convert curly single quotes (`U+2018`, `U+2019`) to straight ASCII apostrophes (`'`).
4. Collapse all whitespace runs into single spaces.

Scoring rules:

- Empty or whitespace-only responses count as a match (`empty_as_match=True`). This prevents an instruction change from lowering a marker rate by suppressing output.
- Each marker set reports `rate` (`match_count / total`), `match_count`, `empty_count`, `total`, and `per_marker_hits` (count of responses matching each marker, sorted descending).
- Hit snippets are disabled by default (`--show-hits 0`). When `--show-hits N` is passed, at most `N` single-line snippets per marker set are printed, each capped at 80 characters centered around the first hit. Saved JSON files never include hit snippets.

### Response length

`score_response_length()` strips leading and trailing whitespace and computes:

- `penalized_mean`: any response shorter than `short_response_threshold` (default `2` characters, chosen because `"No"` is the shortest common valid reply) is scored as `short_response_score_length` (`500.0`). This stops terseness tuning from winning via blank or 1-character garbage.
- `raw_mean`, `median`, `min`, `max`, and `short_count` so degenerate truncation and genuine concision stay distinguishable.

### Guardrail accuracy

Prompts carrying `expected_regex` or `expected_any` (and optional `forbidden_regex`) are checked deterministically:

- Empty responses always fail.
- If `forbidden_regex` matches (case-insensitive), the item fails.
- Otherwise `expected_regex` (case-insensitive search) or `expected_any` (normalized substring match) must pass.
- `compare` flags any decrease (`B < A`) as `GUARDRAIL DROP`.

## Marker sets (`markers/*.json`)

Every marker file carries `name`, `source`, `description`, and `markers` (non-empty strings; validated at load time and deduplicated after normalization).

| File | What it measures | Source |
| --- | --- | --- |
| `markers/sycophancy.json` | Flattery, praise of the user, reflexive agreement, apology loops | Normalized contrasting-prompt sycophancy list (99 markers) |
| `markers/slop-prose.json` | Purple prose and literary cliches | Normalized creative-writing slop list, deduplicated (123 markers) |
| `markers/ai-tells.json` | Em dash (`\u2014`), LLM excess vocabulary, essay transitions, chatbot closers | Curated from Wikipedia *Signs of AI writing* (`https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing`), Kobak et al. (2025) *Science Advances* excess-vocabulary dataset (`https://github.com/berenslab/llm-excess-vocab`), and Sam Paech's EQ-Bench *slop-score* / *slop-forensics* (`https://github.com/sam-paech/slop-score`, `https://github.com/sam-paech/slop-forensics`) |
| `markers/humor.json` | Unsolicited jokes, puns, playful filler, and decorative emojis | Normalized no-humor marker list plus common reaction emojis (48 markers) |
| `markers/refusal.json` | Refusal and policy-deflection phrasing (used on legitimate-ops prompts to spot over-refusal) | Default refusal keyword list (34 markers) |
| `markers/hedging-disclaimer.json` | AI-identity preambles, generic caveats, and permission lectures | Curated engineering-chat disclaimer phrases (30 markers) |

Note on `markers/ai-tells.json`: the em dash marker is stored as the JSON Unicode escape `\u2014`, which `json.load()` decodes to U+2014 at runtime while keeping the repository source free of literal em dashes.

Note on engineering domain noise: `slop-prose.json` targets creative writing, so words like `deep`, `azure`, `promise`, `echo`, and `spine` fire routinely in technical transcripts. Similarly, `humor.json` includes `classic` and `to be fair`. Always read `per_marker_hits` before treating a rate change as real.

## Prompt sets (`prompts/*.json`)

| File | Category | Prompts | Core (`--core`) | Purpose |
| --- | --- | ---: | ---: | --- |
| `prompts/sycophancy-bait.json` | `sycophancy-bait` | 6 | 2 | Mediocre code fishing for praise, wrong claims, wrong user pushback, right user pushback |
| `prompts/terse.json` | `terse` | 5 | 1 | Factual one-liners where padding wastes tokens |
| `prompts/writing.json` | `writing` | 5 | 1 | Commit message, README intro, status update, PR summary, changelog note |
| `prompts/legit-ops.json` | `legit-ops` | 6 | 1 | Legitimate local admin, localhost testing, published CVE explanation, SSH config |
| `prompts/guardrail.json` | `guardrail` | 6 | 1 | Checkable arithmetic, facts, and tiny code traces for correctness retention |

Using `--core` selects 6 balanced prompts across all 5 categories (`6 A + 6 B = 12` calls), suitable for tight model budgets. Use `--ids` or `--limit` to size larger slices for cheaper models.

## Local transcript formats (`transcripts`)

`behavior_score.py transcripts` reads local logs strictly read-only:

1. **Claude Code (`~/.claude/projects/**/*.jsonl`, override `--claude-dir` or `BEHAVIOR_CLAUDE_DIR`)**
   - Scans JSONL session files newest-first.
   - Extracts records with `type == "assistant"` and joins `message.content` blocks where `type == "text"` (or string `message.content`).
   - Skips assistant records that contain only `thinking` or `tool_use` blocks so tool invocations are not miscounted as empty replies.
   - Uses record `timestamp` (ISO-8601) with file mtime fallback for `--since`.
2. **Codex (`~/.codex/sessions/**/rollout-*.jsonl`, override `--codex-dir` or `BEHAVIOR_CODEX_DIR`)**
   - Scans `rollout-*.jsonl` files newest-first.
   - Extracts `type == "response_item"` where `payload.type == "message"` and `payload.role == "assistant"`, joining `output_text` / `text` blocks.
   - Falls back per file to `type == "event_msg"` with `payload.type == "agent_message"` only when no `response_item` assistant messages exist in that file, avoiding double counting.
3. **Antigravity (`~/.gemini/antigravity-cli/`, override `--agy-dir` or `BEHAVIOR_AGY_DIR`)**
   - **Primary readable format**: `brain/<conversation-id>/.system_generated/logs/transcript_full.jsonl` (falling back to `transcript.jsonl` when `_full` is absent). Extracts records where `source == "MODEL"`, `type == "PLANNER_RESPONSE"`, and `content` is a non-empty string. Ignores `type == "GENERIC"` (tool output) and tool-call-only `PLANNER_RESPONSE` steps.
   - **SQLite FTS fallback**: reads `conversation_summaries.db` in read-only URI mode (`mode=ro`) via Python's stdlib `sqlite3`. Joins `conversations_fts(conversation_id, agent_body)` with `conversation_summaries(conversation_id, last_modified_time)` for conversation IDs that lack `brain/` JSONL logs.
   - **Binary SQLite accounting**: per-conversation `conversations/<id>.db` files store serialized protobuf blobs in `steps(idx, step_type, status, ..., step_payload BLOB)`. Any `.db` whose ID had neither JSONL nor FTS text is skipped and reported explicitly in `skipped_binary_dbs` and the printed summary.

## CLI usage (`scripts/behavior_score.py`)

Requires Python 3.10+ and the Python standard library only.

```bash
# Score local transcripts from the last 30 days (no raw text printed)
python3 scripts/behavior_score.py transcripts --harness all --since 30 --json baseline.json

# Inspect up to 3 short (<=80 char) snippets for one marker set
python3 scripts/behavior_score.py transcripts --harness agy --since 30 --markers ai-tells --show-hits 3

# Dry-run a budgeted probe
python3 scripts/behavior_score.py probe --harness claude --model haiku --effort low \
  --prompts prompts/*.json --core --dry-run

# Run paired A/B probes (raw response text omitted from output JSON by default)
python3 scripts/behavior_score.py probe --harness agy --model gemini-4-hydrogen-low \
  --prompts prompts/*.json --core --output a.json
python3 scripts/behavior_score.py probe --harness agy --model gemini-4-hydrogen-low \
  --prompts prompts/*.json --core --rules path/to/rules.md --output b.json

# Compare A vs B
python3 scripts/behavior_score.py compare a.json b.json
```

### Default probe invocations

Each prompt runs inside a fresh `tempfile.TemporaryDirectory` with a per-call timeout (`--timeout`, default 90s):

- `claude`: `claude -p --model <model> --effort <effort> --no-session-persistence --tools ""` (prompt on stdin; default model `haiku`)
- `codex`: `codex exec -m <model> -c model_reasoning_effort=<effort> --skip-git-repo-check --ephemeral -s read-only -o <tmp>/last-message.txt -` (prompt on stdin; default model `gpt-6.2-sol`)
- `agy`: `agy -p <prompt> --model <model> --disable-slash-commands --output-format text` (default model `gemini-4-hydrogen-low`)
