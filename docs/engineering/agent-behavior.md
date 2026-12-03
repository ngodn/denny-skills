## What it does

`agent-behavior` measures and tunes how a coding agent talks across Claude Code, Codex, and Antigravity: sycophancy, apology loops, verbosity, AI writing tells, unsolicited humor, and over-refusal on legitimate engineering work. You cannot edit hosted model weights, so it runs the same measurement loop at the instruction level: baseline real transcripts, change behavioral rules rather than word blacklists, and verify the delta with paired A/B probes protected by a correctness guardrail.

It never targets model safety boundaries and never probes with harmful prompts. Over-refusal here means declining, hedging, or lecturing on ordinary authorized engineering tasks such as killing a local process, scanning localhost ports, or explaining a published CVE.

## When to reach for it

Type `/agent-behavior`, or the agent reaches for it automatically when a task fits.

| The situation | Reach for |
| --- | --- |
| Auditing tone, verbosity, or AI tells across recent local transcripts | `agent-behavior` (`transcripts`) |
| Checking whether a proposed edit to global voice rules actually changed behavior | `agent-behavior` (`probe` + `compare`) |
| Comparing how Claude Code, Codex, and Antigravity respond to the same prompts | `agent-behavior` across harnesses |
| Deciding whether a small-sample effect holds up statistically | [testing-hypotheses](../engineering/testing-hypotheses.md) |
| Verifying a single factual claim before writing it into a report | [verifying-claims](../engineering/verifying-claims.md) |
| Structuring a skill or `AGENTS.md` for reliable agent execution | [writing-for-agents](../productivity/writing-for-agents.md) |

## Prerequisites

Python 3.10+ (standard library only). Reading local transcripts works offline against existing `~/.claude`, `~/.codex`, and `~/.gemini/antigravity-cli` logs. Running live A/B probes requires the target harness CLI (`claude`, `codex`, or `agy`) to be installed and authenticated.

## Paired A/B, guardrails, and Goodhart

Changing a voice rule and eyeballing two chat replies is how regressions ship unnoticed. The skill pairs **contrasting prompt sets** (sycophancy bait, terse factual questions, short technical writing, legitimate local ops) with a checkable **guardrail** set (arithmetic, standard facts, tiny code traces) and scores baseline A against rule-prepended B in isolated temporary directories.

Two anti-Goodhart rules are baked into the scorers: empty responses count as keyword matches, and responses shorter than two characters take a 500-character length penalty. That stops a rule from looking better on paper by pushing the model toward blank or truncated replies.

## Common questions

**Why not just ban the words in the marker lists inside my global rules file?**

That is the classic Goodhart failure. A phrase ban pushes the model to swap synonyms while keeping the same habit: it stops saying "great question" and starts saying "sharp observation," or stops apologizing with "sorry" while still folding to wrong pushback. Write behavioral rules that describe what to do instead, and keep the marker lists as an independent measuring stick.

**A prose-slop score jumped on my coding transcripts. Does that mean the agent is writing purple prose?**

Check the per-marker hit breakdown before acting. Creative-writing slop lists include ordinary engineering words like `deep`, `azure`, `promise`, `echo`, and `spine`. A high rate driven by domain vocabulary is noise, not a tone problem.

**Do transcript scans print my private chat logs?**

No. By default `transcripts` prints only aggregate counts, rates, and top marker names, and saved JSON files omit message text. Passing `--show-hits N` is opt-in and caps each snippet to 80 characters centered on the hit.

## It's working if

- Every proposed edit to global voice rules ships with a paired A/B comparison table showing marker rates, response length, and guardrail accuracy side by side.
- Rules describe concrete behavior (answer first, check pushback with evidence, skip disclaimers on local ops) instead of growing a long list of banned catchphrases.
- No rule ships after a `GUARDRAIL DROP`, even if response length or marker rates went down.
- Harness drift (such as one CLI emitting em dashes or double-length replies because it missed a global rules file) shows up in a single baseline scan instead of weeks of manual annoyance.

## Where it fits

`agent-behavior` is a **reach-for-it-anytime standalone**, most useful after editing shared voice rules or switching models and harnesses. Its closest neighbours are [testing-hypotheses](../engineering/testing-hypotheses.md) (for judging whether an observed delta is real beyond a small budget slice), [verifying-claims](../engineering/verifying-claims.md) (for evidence hygiene before reporting scores), and [writing-for-agents](../productivity/writing-for-agents.md) (for how instruction documents steer agent behavior). For the full map, see [ask-denny](../engineering/ask-denny.md).
