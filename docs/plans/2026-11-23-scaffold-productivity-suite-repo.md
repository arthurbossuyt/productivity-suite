# Scaffold public productivity-suite plugin repo

**Ticket:** https://app.notion.com/p/421609f4daef8134ba20f674857f7220 · **Branch:** `feat/scaffold-productivity-suite-repo` · **Created:** 2026-11-23
**Recommended session:** Sonnet 5.5 · medium: four sequential tasks with clear files; the orchestrator only dispatches and checks Verify output.

## TL;DR
A new public repo, set up as a Claude Code plugin marketplace with two plugins: `focus` (pm-challenger) and `session-tools` (context-manager plus its PostToolUse hook). A small leak scanner runs from the pre-push hook and blocks any push that contains personal data. After the merge, the maintainer's machine switches from the `~/.claude/skills` copies to the plugin installed from this local folder.

## Critical decisions
Settled in exploration. Do not relitigate.
- The repo is `~/productivity-suite`, pushed as the public `arthurbossuyt/productivity-suite`. It is installed as a local directory marketplace, as endurance-coach is, so edits are live.
- Plugins appear only once they have a skill: no build-flow placeholder.
- The leak scanner is a new small `scripts/leak-scan`, not endurance-coach's athlete-YAML scanner. Its denylist lives outside the repo at `~/.productivity-suite/leak-denylist.txt`. It scans pushed blobs, commit messages and paths. It runs locally only, never in CI.
- The maintainer's full name and GitHub handle are allowed only in `README.md`, `LICENSE`, `.claude-plugin/marketplace.json` and `plugins/*/.claude-plugin/plugin.json` (author, owner and install lines). The vault path and Notion IDs are allowed nowhere.
- No reference to the maintainer as a person or to their situation in skill text: use "the user" or an instruction instead.
- context-manager state stays in `~/.claude/context-manager/`, unchanged.
- pm-challenger's handoff to `/explore` and `/create-plan` becomes conditional: "if the user has a spec or planning step (e.g. build-flow's /explore)".
- Public from the first push. The hook is on before any content commit.
- The switch is one post-merge step: install, remove the settings.json hook, archive the old copies, then verify.
- The README is short: what it is, install, one paragraph per plugin, the 4-Hour Work Week angle for `focus`, MIT licence, no em-dashes.

## Acceptance criteria
- AC-01: Given a fresh clone, when `claude plugin validate .` runs, then the marketplace and both plugins (focus, session-tools) validate.
- AC-02: Given the plugin installed from the local directory marketplace, when a session starts, then the stream-json init event lists focus:pm-challenger and session-tools:context-manager.
- AC-03: Given the switch is done, when a session runs past the health threshold, then exactly one [context-manager] warning fires (no settings.json hook left) and state keeps writing to ~/.claude/context-manager/.
- AC-04: Given context-manager's SKILL.md, when grepped, then no `~/.claude/skills/` path remains; scripts are called via the skill base directory.
- AC-05: Given pm-challenger's SKILL.md, when read without build-flow installed, then its handoff to /explore and /create-plan is conditional.
- AC-06: Given a commit containing a denylist entry (name, handle, vault path or a Notion ID), when pushed, then the pre-push hook blocks it; a clean push passes.
- AC-07: Given the repo, when grepped for "Arthur", "arthurbossuyt" or the vault path, then only README author/licence lines match.
- AC-08: Given ~/.claude/skills, when listed, then pm-challenger and context-manager are gone and sit in ~/.claude/skills-archive/.

## Tasks
Markers: ⬜ todo · 🔄 doing · ✅ done · ⛔ blocked

### 1. Leak guard: denylist scanner and pre-push hook · ✅ · [infra] · Opus 5.5 / high
**Files:** `scripts/leak-scan`, `.githooks/pre-push`, `.gitignore`, `CLAUDE.md`, `~/.productivity-suite/leak-denylist.txt` (outside the repo)
**Do:**
- **Denylist file.** Create `~/.productivity-suite/leak-denylist.txt`, one needle per line, `#` for comments. Seed it with: `Arthur`, `Bossuyt`, `arthurbossuyt`, the vault path (from the "Knowledge Vault" section of `~/.claude/CLAUDE.md`), and every Notion ID (dashed and undashed) found by grepping `~/.claude/skills/*/SKILL.md` and `~/.claude/skills/quick-task-capture/projects.json`.
- **Scanner.** Write `scripts/leak-scan` in Node, zero dependencies, about 80 lines. It runs `--revs <rev-list args>` for the pre-push hook, or `--all` by default. It matches case-insensitively in every blob, every commit message, every path and the working tree (tracked files plus untracked-not-ignored). Undashed 32-hex needles also match their dashed form.
  - Name and handle needles are allowed only in the files listed in Critical decisions.
  - Output is `<commit|WORKTREE>:<path>:<line>  needle #<n>`. Never print the needle itself.
  - Exit codes: 0 clean, 1 hits, 2 setup error (for example, no denylist file).
- **Hook.** Write `.githooks/pre-push`, modelled on `~/endurance-coach/.githooks/pre-push`. It scans only the commits being pushed (`--revs <tips> --not --remotes=<remote>`). With no denylist it prints a skip message. It blocks on any hit and never mentions `--no-verify` as an option.
- **Setup and docs.** Run `git config core.hooksPath .githooks`. Write `CLAUDE.md` with the leak rules, the hook setup and endurance-coach gotchas G-02 and G-03 restated, referring to "the maintainer", never a name.
**Verify:**
1. `node scripts/leak-scan` exits 0 on the branch.
2. Plant the vault-path needle (copied from the denylist with a shell substitution, so it never appears in this plan) in a throwaway file on a temp branch, commit it, and run `node scripts/leak-scan --revs HEAD`: it must exit 1 and print the path but not the value. Then delete the temp branch.
3. Plant the name in `README.md` on the temp branch: no hit.
**Satisfies:** AC-06, AC-07
**Why this model:** security tooling with endurance-coach gotchas in play, and its *Do* runs past 5 lines.

### 2. Marketplace and focus plugin with pm-challenger · ✅ · [infra] · Sonnet 5.5 / medium
**Files:** `.claude-plugin/marketplace.json`, `plugins/focus/.claude-plugin/plugin.json`, `plugins/focus/skills/pm-challenger/SKILL.md`
**Do:**
- Model `marketplace.json` on `~/endurance-coach/.claude-plugin/marketplace.json`: name `productivity-suite`, one plugin entry `focus` with `source: "./plugins/focus"`, MIT licence.
- Copy `~/.claude/skills/pm-challenger/SKILL.md` verbatim, except lines 109 and 153. There, make the `/explore` and `/create-plan` handoff conditional, per Critical decisions.
**Verify:**
- `claude plugin validate .` passes.
- `grep -n "/explore" plugins/focus/skills/pm-challenger/SKILL.md` shows only conditional wording.
- `node scripts/leak-scan` exits 0.
**Satisfies:** AC-01, AC-05
**Why this model:** follows an existing marketplace file. The only judgement call is two wording edits.

### 3. session-tools plugin: context-manager and its hook · ✅ · [infra] · Opus 5.5 / high
**Files:** `.claude-plugin/marketplace.json`, `plugins/session-tools/.claude-plugin/plugin.json`, `plugins/session-tools/skills/context-manager/` (`SKILL.md`, `scripts/context_health.py`, `references/checkpoint-template.md`), `plugins/session-tools/hooks/hooks.json`
**Do:**
- Add `session-tools` to the marketplace.
- Copy the context-manager skill verbatim. Replace the hardcoded `python3 ~/.claude/skills/context-manager/scripts/...` calls (SKILL.md:29, :86, :122) with `python3 <skill base directory>/scripts/context_health.py ...` (G-03). Leave `~/.claude/context-manager/` state paths as they are.
- Write `hooks/hooks.json` with a PostToolUse hook, matcher `*`, timeout 10, running `python3 "${CLAUDE_PLUGIN_ROOT}/skills/context-manager/scripts/context_health.py" --hook`. Use `~/.claude/plugins/**/superpowers/**/hooks/hooks.json` as the format reference.
- Check whether bare `python3` resolves in a hook environment (`env -i PATH=/usr/bin:/bin python3 --version`). If it doesn't, use the absolute CommandLineTools path from `~/.claude/settings.json:15` and record that in Notes.
**Verify:**
- `claude plugin validate .` passes.
- `grep -rn "\.claude/skills" plugins/session-tools` returns nothing.
- `echo '{}' | python3 plugins/session-tools/skills/context-manager/scripts/context_health.py --hook` exits 0.
- The init event, read per G-02 and without needing a model reply, lists both skills: `claude --plugin-dir plugins/focus --plugin-dir plugins/session-tools -p hi --output-format stream-json --verbose | head -1`.
- `node scripts/leak-scan` exits 0.
**Satisfies:** AC-01, AC-02 (pre-merge check), AC-04
**Why this model:** hook wiring plus the PATH gotcha and an unverified Python path.

### 4. README and LICENSE · ✅ · [infra] · Sonnet 5.5 / low
**Files:** `README.md`, `LICENSE`
**Do:**
- Write the README per Critical decisions. Install commands: `/plugin marketplace add arthurbossuyt/productivity-suite`, then `/plugin install focus@productivity-suite` and `/plugin install session-tools@productivity-suite`.
- Explain that `focus` grows with the 4-Hour Work Week skills, and that session-tools stores its state in `~/.claude/context-manager/`. No em-dashes.
- Write an MIT LICENSE.
**Verify:**
- `grep -c "—" README.md` returns 0.
- `grep -rni "arthur" --exclude-dir=.git . | grep -v -e README.md -e LICENSE -e plugin.json -e marketplace.json -e docs/plans` returns nothing.
- `node scripts/leak-scan` exits 0.
**Satisfies:** AC-07
**Why this model:** copy only.

## Post-release
Run with the maintainer after the merge. These steps change `~/.claude`, outside the repo.
1. Create the public GitHub repo and push `main`. The pre-push hook must pass.
2. Add `productivity-suite` to `extraKnownMarketplaces` in `~/.claude/settings.json` as a `directory` source at `~/productivity-suite`, and enable `focus@productivity-suite` and `session-tools@productivity-suite`.
3. In the same edit, delete the `PostToolUse` context-manager hook from `~/.claude/settings.json`. Keep the session-retro `Stop` hook.
4. Move `~/.claude/skills/pm-challenger` and `~/.claude/skills/context-manager` to `~/.claude/skills-archive/<name>-2026-11-23`. (AC-08)
5. In a new session:
   - The init event lists `focus:pm-challenger` and `session-tools:context-manager`. (AC-02)
   - `/pm-challenger` (bare) triggers, or note that only `/focus:pm-challenger` does.
   - A long session shows exactly one `[context-manager]` warning, and `~/.claude/context-manager/state/` gets a fresh file. (AC-03)

## Review log
<!-- /peer-review appends one table per round -->
### Round 1 · 2026-11-24 · leads: self (/code-review), sonnet, haiku (fable unavailable: no usage credits)
| # | Lead | Sev | Finding | Verdict | Why / commit |
|---|---|---|---|---|---|
| 1 | self | Important | Commit headers carry the personal email; leak-scan skipped headers | ✅ | 17564ba + history rewritten to noreply address |
| 2 | self | Important | `context_health.py --install` adds a duplicate settings.json hook | ✅ | 17564ba (install removed, uninstall kept) |
| 3 | self | Nit | Name/handle allowance inferred from needle shape | ✅ | 17564ba (`allow-in-docs:` marker) |
| 4 | self | Nit | Pre-push blocked on untracked worktree files | ✅ | 17564ba (`--revs` skips worktree) |
| 5 | self | Nit | `#` anywhere truncated a needle | ✅ | 17564ba |
| 6 | self | Nit | Missing object crashed the scan as "hits" | ✅ | 17564ba (exit 2) |
| 7 | self | Pre-existing | calibration.jsonl grows unbounded | ✅ | 17564ba (`calibration_max_bytes`) |
| 8 | sonnet | Medium | pre-push fails open without a denylist | ❌ | Critical decision: skip message without denylist (public clones have none) |
| 9 | sonnet | Low | Annotated tag messages/taggers not scanned | ✅ | 827e66b |
| 10 | sonnet | Low | `" #"` inside a needle starts a trailing comment | ❌ | Documented trade-off (leak-scan header, CLAUDE.md); follows from round fix #5 |
| 11 | sonnet | Low | pm-challenger description and inputs still assume /explore | ✅ | 827e66b |
| 12 | sonnet | Low | `--uninstall` on invalid settings.json exits 0 silently | ✅ | 827e66b (stderr message, exit 1) |
| 13 | sonnet | Low | Legacy and plugin hooks can both run during migration | ❌ | Post-release step 3 removes the legacy hook in the same edit |
| 14 | haiku | Medium | Path split at first tab drops the rest of a filename | ✅ | 827e66b (also the blob-key split) |
| 15 | haiku | Medium | Re-nudge every 25 calls contradicts "exactly one warning" | ❌ (README ✅) | AC-03 means one per fire, not two hooks; re-nudge is intended (`renudge_every`). README wording fixed in 827e66b |
| 16 | haiku | Medium | pm-challenger names the maintainer's Notion/vault/metrics setup | ✅ | 827e66b |
| 17 | haiku | Low | Conditional handoff names build-flow's /explore | ❌ | Intended example: build-flow is a planned plugin in this marketplace |
| 18 | haiku | Low | Em-dashes in published skill text | ✅ | 827e66b (also hook warning strings) |
| 19 | haiku | Low | UTF-8 offset drift on invalid bytes | ⏭ | Pre-existing; ticket https://app.notion.com/p/422609f4daef8114a630eff3da7c9e69 |
| 20 | haiku | Low | `--checkpoint-done` doesn't quiet warnings while context stays high | ❌ | By design: the remedy is a fresh session, staying keeps warning |
| 21 | haiku | Low | First-run parse can exceed the 10s hook timeout on huge transcripts | ⏭ | Pre-existing; same ticket as #19 |

## Notes
<!-- deviations recorded during execution -->
- In this plan file, the maintainer's handle appears only in the repo slug and install lines. The leak-scan allowlist must cover `docs/plans/` for the handle as part of the repo URL, or the plan itself will block the push. Task 1 decides how: allowlist `docs/plans/*.md` for name/handle needles only. The vault path and Notion IDs stay blocked everywhere.
- Task 1: leak-scan treats a needle as name/handle by shape (plain word, no `/ ~ @` or whitespace, not hex); only those are allowed in README, LICENSE, marketplace.json, plugin.json and docs/plans/*.md. `needle #<n>` is the denylist line number. `$LEAK_DENYLIST` overrides the denylist path. Script is 111 lines. The plan ticket Notion ID is not in any skill file, so not in the denylist.
- Task 2: `/explore` still appears unconditionally at SKILL.md:6 (description trigger) and :35 (reads an `## Exploration` section if present). Kept verbatim per the plan (only 109 and 153 were to change); both are descriptive, not handoffs. Lines 109 and 153 also dropped their `/create-plan` mention.
- Task 3: bare `python3` resolves under `env -i PATH=/usr/bin:/bin` (/usr/bin/python3 3.9.6, script has `from __future__ import annotations`), so hooks.json uses bare python3. SKILL.md ~111-114: the vault-specific `handoff` instruction became "if the user has a skill for durable session notes (e.g. a `handoff` skill), invoke it". G-02: line 1 of the stream-json output is a `hook_started` event, so use `grep -m1 "\"subtype\":\"init\""` instead of `head -1` (also for the post-release check).
