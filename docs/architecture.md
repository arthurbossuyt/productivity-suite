# Architecture

How the repo is laid out and the rules a change has to respect. Leak rules and gotchas live in [CLAUDE.md](../CLAUDE.md).

## Layout

| Path | What it is |
|---|---|
| `.claude-plugin/marketplace.json` | The marketplace. Lists every plugin with `source: "./plugins/<name>"`. |
| `plugins/<name>/.claude-plugin/plugin.json` | One plugin's manifest (name, version, description, author, MIT). |
| `plugins/<name>/skills/<skill>/SKILL.md` | A skill, plus its `scripts/` and `references/` when it has them. |
| `plugins/<name>/hooks/hooks.json` | Hooks the plugin ships, run via `${CLAUDE_PLUGIN_ROOT}` (G-03). |
| `scripts/leak-scan` | Local denylist scanner (Node, no dependencies). See CLAUDE.md, Leak guard. |
| `.githooks/pre-push` | Runs `leak-scan --revs` on the commits being pushed. |
| `docs/plans/` | One plan per feature branch, with its Review log. Committed and public. |

## Plugins today

- **focus** (`plugins/focus/`): skills for working on what matters. Ships `pm-challenger` and `idea-check` (quick business-idea triage; a deeper opportunity analysis may follow as its own skill). The 4-Hour Work Week skills (80/20 review, productive-vs-active check-in) join it as each is built.
- **session-tools** (`plugins/session-tools/`): `context-manager` plus a PostToolUse hook (`hooks/hooks.json`) that runs `scripts/context_health.py --hook`. State, config and the calibration log live in `~/.claude/context-manager/`, outside the plugin, so they survive plugin updates. The log is capped by `calibration_max_bytes` in that `config.json`.
- **pm-craft** (`plugins/pm-craft/`): `pm-coach` and `working-backwards`. pm-coach keeps its config (level, context, log_dir) and log under `~/.productivity-suite/pm-coach/`; `log_dir` can point elsewhere. Source material is paraphrased in each skill's `references/`, with attribution.
- **build-flow** (planned): the ticket-to-release skill chain. It is added by its own port ticket, not as an empty placeholder.

## Adding or porting a skill

1. Put it in the plugin that matches its job; a new plugin only when it has a skill to ship. Add the plugin to `marketplace.json` with its own `plugin.json`.
2. Porting from `~/.claude/skills/`: run the G-05 grep and make every hit generic or conditional. Scripts are called as `<skill base directory>/scripts/<name>` in SKILL.md (G-03).
3. A skill that needs a hook ships it in `hooks/hooks.json`. Never a script mode that writes `~/.claude/settings.json`: it duplicates the plugin hook (`context_health.py --uninstall` exists only to remove a legacy one).
4. Persistent state goes under `~/.claude/<skill>/` or `~/.productivity-suite/`, never inside the plugin folder (it is a versioned cache).
5. Verify: `claude plugin validate .`, the init-event load check (G-02), `node scripts/leak-scan`.

## Decisions to respect

- One copy per skill: once ported, the plugin is the only copy on the maintainer's machine and the `~/.claude/skills/` original is archived. No parity gate.
- The maintainer installs this repo as a local `directory` marketplace, so edits are live without publishing.
- Skill text never describes the maintainer or their setup. Personal context comes from the user's own CLAUDE.md or memory at runtime.
- Ticket backends: Notion only for build-flow, set up through a `/setup` step that writes IDs to `~/.productivity-suite/config.json`.

Plan that set this up: [docs/plans/2026-11-23-scaffold-productivity-suite-repo.md](plans/2026-11-23-scaffold-productivity-suite-repo.md).
