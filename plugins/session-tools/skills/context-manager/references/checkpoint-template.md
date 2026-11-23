# Checkpoint: <task name>

<!--
Written for a Claude instance that has NEVER seen the session that produced it.
It gets this file and nothing else. Two tests before you save:

  1. Could someone resume the work from this file alone?
  2. Would they avoid redoing anything already settled?

If either answer is no, the checkpoint is not finished. Concrete over complete:
real paths, real commands, real error text. No narration of what happened.
-->

## Objective

One or two sentences. What "done" looks like for the whole task, not this session.

## Current phase

Which slice of the objective is in flight right now.

## Done

- [x] Settled and verified — with the evidence (test name, command output, URL).
- [x] One line each. If it is not actually verified, it belongs under In flight.

## In flight

What is half-built right now, and precisely how far it got.

## Relevant files

- `path/to/file.ts:120` — why it matters (not what it contains)
- Keep to files the next session must actually open. A long list is a smell:
  it usually means the task needs splitting, not a longer checkpoint.

## Decisions (and why)

- Decision — the reasoning that produced it.
- The "why" is the load-bearing part. Without it the next session relitigates
  the decision and burns the context this checkpoint was meant to save.

## Rejected approaches

- Approach — why it failed, with the concrete symptom.
- This is the highest-value section. It is the one thing a fresh session cannot
  rediscover cheaply, and the thing it will otherwise retry.

## Current blocker

The exact failure. Real error text, real command, real file:line. Not "tests fail".

## Next action

The single next concrete step. Specific enough to start on without deciding
anything first.

## Do not revisit

- Areas that are settled and out of scope.
- Explicitly fencing these off stops a fresh session from "helpfully" re-exploring
  ground that already cost you a context window.

## Open questions

- Genuinely unresolved things, flagged as unresolved so they are not mistaken
  for decisions.
