---
name: context-manager
description: >
  Use when a session's working context is getting long, messy, or degraded (a
  [context-manager] health warning arrives, answers get worse while the model
  repeats itself or re-reads files it already read, several fixes in a row have
  failed, the work has drifted across unrelated parts of the codebase, or the
  context meter is climbing. Also use when starting a large multi-phase task
  that will not fit cleanly in one session, when asked to "checkpoint", "save
  task state", "resume from a checkpoint", "start fresh but keep the state", or
  to calibrate/tune when context degradation actually starts.
---

# Context Manager

Quality degrades long before the context window is full. Attention spreads
across accumulated tool output, superseded plans, and dead hypotheses, so a
messy session at 24% can reason worse than a clean one at 35%.

**Core principle: keep the active reasoning state small, coherent and
task-specific. Sessions are disposable; the checkpoint is what's durable.**

Context quality matters more than context quantity. Never treat a percentage
alone as the trigger.

## Reading session health

```bash
python3 <skill base directory>/scripts/context_health.py --report
```

Add `--session <session_id>` to account for checkpoints already taken, or
`--transcript PATH` for a specific session. `--json` for machine-readable output.

Reports a 0–100 score from six deterministic signals: context %, failure count,
share of context that is raw tool output, files touched, switches between areas
of the codebase, and tool calls since the last checkpoint. **The score locates
the problem. The named drivers tell you which intervention to reach for.**

A `PostToolUse` hook computes this after every tool call and injects a
`[context-manager]` warning when health degrades. It is silent while healthy and
never fires twice for the same escalation.

## Choosing the intervention

```dot
digraph intervention {
    "Health degraded" [shape=diamond];
    "Still one coherent task?" [shape=diamond];
    "Driver = raw tool output?" [shape=diamond];
    "Continue, say why" [shape=box];
    "Compact (focused)" [shape=box];
    "Checkpoint + fresh session" [shape=box];
    "Split the task" [shape=box];

    "Health degraded" -> "Still one coherent task?";
    "Still one coherent task?" -> "Driver = raw tool output?" [label="yes"];
    "Still one coherent task?" -> "Split the task" [label="no - drifted"];
    "Driver = raw tool output?" -> "Compact (focused)" [label="yes, few failures"];
    "Driver = raw tool output?" -> "Checkpoint + fresh session" [label="no - failures/confusion"];
    "Compact (focused)" -> "Continue, say why";
}
```

| Driver | Intervention |
|---|---|
| High noise ratio, few failures | Focused compaction: the reasoning is fine, the transcript is fat |
| Failures ≥ 3, competing hypotheses | Checkpoint. Compaction preserves the confusion |
| Many area switches | The task drifted. Split it, checkpoint per slice |
| High context %, everything else clean | Continue. Say out loud why you judge it coherent |

A warning is evidence, not an order. Overriding it is fine, but **stating the
reason is not.** An unexamined override is how sessions rot.

## Checkpointing

1. Write the checkpoint **before** context degrades further, since a degraded session
   writes a degraded checkpoint. This is the one step that must not be deferred.
2. Use `references/checkpoint-template.md`. Concrete over complete: real paths,
   real commands, real error text.
3. Save to `<project>/.claude/context/checkpoints/NNN-<slug>.md` and copy to
   `<project>/.claude/context/current.md`. Create the dir; add
   `.claude/context/` to `.gitignore`, because these are disposable working state.
4. Record it so the counters reset:
   ```bash
   python3 <skill base directory>/scripts/context_health.py --checkpoint-done <session_id>
   ```
5. Tell the user to start a fresh session, and give them the one-line opener:
   > Read `.claude/context/current.md` and continue from "Next action". Do not
   > re-explore anything under "Do not revisit".

Raw transcripts are never deleted. They stay in `~/.claude/projects/`. Small
active context, fully recoverable history. If detail is missing from a
checkpoint, retrieve that specific thing from the old transcript rather than
reloading the session.

## Prevention beats recovery

The cheapest context is the context never loaded.

- **Delegate read-heavy work.** Broad searching and codebase exploration go to a
  subagent: it returns the conclusion, not the file dumps. Subagent context is
  a separate window and costs the main session nothing (the monitor ignores
  sidechains for exactly this reason).
- **One job per session.** Understand → implement → test → review are natural
  boundaries. Crossing them mid-session is what drives area switches.
- **Checkpoint at phase boundaries by default**, not only when warned.

## Finishing a task

Checkpoints are disposable local state. When the task itself is done, if the
user has a skill for durable session notes (e.g. a `handoff` skill), invoke it
for the durable write. Do not duplicate its work here. Then clear
`.claude/context/current.md`.

## Calibration

Every hook fire logs a metrics row to
`~/.claude/context-manager/calibration.jsonl`. The log is capped by
`calibration_max_bytes` in `config.json` (default 5 MB; past it the oldest half
is dropped). Set it to `0` to turn calibration logging off.

```bash
python3 <skill base directory>/scripts/context_health.py --calibrate
```

Thresholds in `~/.claude/context-manager/config.json` are **hypotheses, not
constants** (`watch_below: 70`, `checkpoint_below: 45`, `window_tokens: 0` =
auto-detect). After ~10 real sessions, run `--calibrate` and compare the buckets
against the user's own quality impressions to find which signal actually
predicts degradation for them. The answer is usually *not* context %.

## Common mistakes

| Mistake | Why it fails |
|---|---|
| Treating the % as the trigger | Failure entropy and drift degrade sessions at 20% |
| Compacting a confused session | Preserves the confusion, discards the evidence |
| Checkpointing after quality drops | A degraded session writes a degraded checkpoint |
| Checkpoint that narrates the session | The next session needs state, not history |
| Omitting rejected approaches | The one thing a fresh session cannot rediscover cheaply |
| Splitting an already-coherent task | Boundaries cost handoff fidelity, so only split on evidence |
| Ignoring the warning silently | Overriding is fine. Overriding without saying why is not |
