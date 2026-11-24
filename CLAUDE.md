# productivity-suite

A public Claude Code plugin marketplace. Each plugin lives in `plugins/<name>/` and ships skills (and hooks) for everyday work sessions.

## Leak guard

This repo is public from the first push. Personal data must never land in a commit.

- **Denylist:** `~/.productivity-suite/leak-denylist.txt`, outside the repo, one needle per line, `#` at line start for comments (` #` after a needle starts a trailing comment). It holds the maintainer's name and GitHub handle (each written as `allow-in-docs: <needle>`), the maintainer's personal email, the path of the maintainer's local knowledge vault and the maintainer's Notion IDs. Never copy a needle into the repo, a commit message, a plan or a report: refer to it by its `needle #<n>` number.
- **Commit identity:** this repo's `user.email` is the maintainer's GitHub noreply address. The personal email is a needle, and commit author/committer headers are scanned.
- **Where the name and handle may appear:** only needles marked `allow-in-docs:`, and only in commit headers and in `README.md`, `LICENSE`, `.claude-plugin/marketplace.json` and `plugins/*/.claude-plugin/plugin.json` (author, owner and install lines), plus `docs/plans/*.md` (repo slug and install lines). The vault path and Notion IDs are allowed nowhere.
- **Skill text and docs** never refer to the maintainer as a person or to their situation. Write "the user" or an instruction instead; in repo docs write "the maintainer".
- **Scanner:** `node scripts/leak-scan` scans every commit (blobs, commit messages, author/committer headers, paths, and annotated tag objects: tagger line and message) and the working tree (tracked plus untracked-not-ignored). `--revs <rev-list args>` limits it to those commits (plus any annotated tag named in the args) and skips the working tree. Exit 0 clean, 1 hits, 2 setup error (including a missing object in a shallow or partial clone). It prints `<commit|WORKTREE>:<path>:<line>  needle #<n>`, never the needle. It runs locally only, never in CI: CI has no denylist.
- **Fixing a hit:** the hook scans every pushed commit, so removing the text in a new commit is not enough. Amend or rewrite the commits that carry it before pushing.

## Hook setup

Once per clone:

```sh
git config core.hooksPath .githooks
```

`.githooks/pre-push` runs `scripts/leak-scan --revs <pushed tips> --not --remotes=<remote>` and blocks the push on any hit or setup error. Without a denylist file it prints a skip message and lets the push through. Never bypass it.

## Gotchas

### G-02 · Headless `claude -p` fails from inside the Claude desktop app
**Applies when:** a Verify step runs `claude --plugin-dir ... -p ...`.
**Gotcha:** from the desktop app's shell and its terminal pane (including `!` commands), headless `claude` returns `401 OAuth access token has expired`, even after `claude auth login`. To check that a plugin loads, read the `system`/`init` event of `--output-format stream-json --verbose`: it lists plugins and skills before any API call. Anything that needs a model reply has to run from macOS Terminal.
**Source:** endurance-coach `docs/_gotchas.md` G-02.

### G-03 · Plugin scripts are not on PATH
**Applies when:** a SKILL.md or hook tells the model to run a script.
**Gotcha:** a plugin install puts the skill in a cache folder, and nothing adds `scripts/` to PATH or keeps `~/.claude/skills/...` paths valid. In SKILL.md, tell the model to run `<skill base directory>/scripts/<name>`. In `hooks/hooks.json`, use `${CLAUDE_PLUGIN_ROOT}/...`. A bare command name or a hardcoded `~/.claude/skills/` path only works on a machine with a hand-made copy or symlink.
**Source:** endurance-coach `docs/_gotchas.md` G-03.
