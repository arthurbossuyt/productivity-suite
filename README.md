# productivity-suite

A Claude Code plugin marketplace with focused productivity plugins.

## Install

```
/plugin marketplace add arthurbossuyt/productivity-suite
/plugin install focus@productivity-suite
/plugin install session-tools@productivity-suite
/plugin install pm-craft@productivity-suite
```

## Plugins

**focus** holds skills that keep you working on what matters. It starts with `pm-challenger`, which challenges a plan or idea before you build it, and `idea-check`, a one-screen sceptical first read on a business idea or sector. It will grow with skills based on the 4-Hour Work Week.

**session-tools** keeps long sessions healthy. It ships the `context-manager` skill and a PostToolUse hook that checks session health and warns when session health degrades and re-nudges while it stays in the checkpoint band. State is stored in `~/.claude/context-manager/`.

**pm-craft** helps you get better at the craft of product management. `pm-coach` grades your PM work against Ian McAllister's 14 top-1% PM competencies and his Operator's Manual, in daily, weekly and monthly modes, plus tools for doc pre-flights, goals, forecasts, escalations and push-backs. It keeps a log in `~/.productivity-suite/pm-coach/` so each review can see the last one. `working-backwards` drafts or reviews Amazon-style PR/FAQs and will not write the solution before the customer problem holds up. Sources: Ian McAllister's Day 1 Product Management newsletter and his Lenny's Podcast episode, and the Working Backwards PR/FAQ guidance by Colin Bryar and Bill Carr, all paraphrased.

## License

MIT, see LICENSE. Copyright 2026 Arthur Bossuyt.
