#!/usr/bin/env python3
"""Context health monitor for Claude Code.

Reads the live session transcript and turns it into deterministic metrics:
how much context is used, how noisy it is, how many things have failed, and
how much the session has wandered off-task.

Three modes:
  --hook        stdin = Claude Code hook JSON. Updates state, appends a
                calibration row, and prints a nudge when health degrades.
  --report      Human/agent readable report for the current or given session.
  --calibrate   Aggregate the calibration log across sessions.
  --uninstall   Remove a legacy context_health.py hook from
                ~/.claude/settings.json. The plugin's hooks/hooks.json
                provides the hook, so there is no --install.

Everything here is deterministic instrumentation. The semantic judgement
(what to keep, where the task boundary is) belongs to the model, not this file.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

HOME = Path.home()
ROOT = HOME / ".claude" / "context-manager"
STATE_DIR = ROOT / "state"
CONFIG_PATH = ROOT / "config.json"
CALIBRATION_LOG = ROOT / "calibration.jsonl"

DEFAULT_CONFIG = {
    "enabled": True,
    # Context window in tokens. 0 = auto-detect from this project's recent
    # sessions (a project whose sessions have exceeded 200k is on the 1M
    # window). Set explicitly to pin it.
    "window_tokens": 0,
    # Score bands. Hypotheses, not constants -- run --calibrate to tune them.
    "watch_below": 70,
    "checkpoint_below": 45,
    # Re-nudge cadence (in tool calls) once already in the checkpoint band.
    "renudge_every": 25,
    # Penalty knobs.
    "ctx_free_pct": 20.0,
    "ctx_weight": 1.5,
    "failure_free": 1,
    "failure_weight": 8.0,
    "noise_free_ratio": 0.5,
    "noise_weight": 40.0,
    "files_free": 15,
    "files_weight": 1.5,
    "switch_free": 4,
    "switch_weight": 3.0,
    "calls_free": 40,
    "calls_weight": 0.5,
    # Calibration log cap. Past this size the oldest half is dropped.
    # 0 turns calibration logging off.
    "calibration_max_bytes": 5_000_000,
}

ERROR_PATTERNS = re.compile(
    r"(?:^|\n)\s*(?:Traceback \(most recent call last\)|AssertionError|"
    r"error TS\d+|FAILED|FAIL\b|✗|error:|Error:|fatal:|panic:|"
    r"\d+ (?:failed|failing))",
    re.IGNORECASE,
)

FILE_TOOLS = {"Read", "Edit", "Write", "NotebookEdit", "MultiEdit"}


# --------------------------------------------------------------------------
# config


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            cfg.update(json.loads(CONFIG_PATH.read_text()))
        except (json.JSONDecodeError, OSError):
            pass
    return cfg


# --------------------------------------------------------------------------
# transcript parsing (incremental)


WINDOWS = (200_000, 1_000_000)


def infer_window(transcript: str) -> int:
    """Guess this project's context window from its recent sessions.

    Whether a session runs on the 200k or 1M window is not recorded anywhere in
    the transcript, and it cannot be observed from the current session until it
    has already grown past 200k -- by which point every early reading has been
    reported against the wrong denominator. Sibling sessions in the same project
    directory are the best available evidence, and they are stable: the window
    is a property of how the project is run, not of a given session.

    Only the tail of each sibling is read, since usage peaks near the end.
    """
    cur = Path(transcript)
    peak = 0
    try:
        siblings = sorted(
            (p for p in cur.parent.glob("*.jsonl") if p != cur),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )[:5]
    except OSError:
        return WINDOWS[0]

    for p in siblings:
        try:
            with p.open("r", errors="replace") as fh:
                tail = fh.readlines()[-200:]
        except OSError:
            continue
        for line in tail:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if row.get("isSidechain") or row.get("type") != "assistant":
                continue
            u = (row.get("message") or {}).get("usage") or {}
            peak = max(peak, u.get("input_tokens", 0)
                       + u.get("cache_read_input_tokens", 0)
                       + u.get("cache_creation_input_tokens", 0))
    return next((w for w in WINDOWS if peak <= w), WINDOWS[-1])


def blank_state(transcript: str) -> dict:
    return {
        "transcript": transcript,
        "offset": 0,
        "ctx_tokens": 0,
        "turns": 0,
        "tool_calls": 0,
        "tool_output_chars": 0,
        "failures": 0,
        "files": [],
        "files_edited": [],
        "dir_switches": 0,
        "last_dir": None,
        "band": "healthy",
        "last_nudge_calls": 0,
        # Pinned at session start; only ever ratchets up, so a percentage never
        # changes meaning mid-session.
        "window_tokens": infer_window(transcript),
        "peak_ctx_tokens": 0,
        "compactions": 0,
        # reset by `--checkpoint-done`; everything above is session-lifetime
        "checkpoint_at_calls": 0,
        "checkpoints": 0,
    }


def state_path(session_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session_id or "unknown")
    return STATE_DIR / f"{safe}.json"


def load_state(session_id: str, transcript: str) -> dict:
    p = state_path(session_id)
    if p.exists():
        try:
            st = json.loads(p.read_text())
            # Transcript swapped (resume/clear) -> start clean.
            if st.get("transcript") == transcript:
                return st
        except (json.JSONDecodeError, OSError):
            pass
    return blank_state(transcript)


def save_state(session_id: str, state: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = state_path(session_id).with_suffix(".tmp")
    tmp.write_text(json.dumps(state))
    tmp.replace(state_path(session_id))


def _text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        out = []
        for b in content:
            if isinstance(b, dict):
                out.append(b.get("text") or "")
            elif isinstance(b, str):
                out.append(b)
        return "\n".join(out)
    return ""


def _top_dir(path: str, cwd: str) -> str | None:
    if not path:
        return None
    try:
        rel = os.path.relpath(path, cwd) if cwd else path
    except ValueError:
        rel = path
    if rel.startswith(".."):
        return "<outside>"
    parts = [p for p in rel.split(os.sep) if p not in ("", ".")]
    return parts[0] if len(parts) > 1 else "<root>"


def consume(state: dict, cwd: str) -> dict:
    """Parse only the bytes appended since the last run."""
    path = Path(state["transcript"])
    if not path.exists():
        return state

    size = path.stat().st_size
    if size < state["offset"]:  # truncated/rotated
        state.update(blank_state(state["transcript"]))

    files = set(state["files"])
    edited = set(state["files_edited"])

    with path.open("r", errors="replace") as fh:
        fh.seek(state["offset"])
        for line in fh:
            if not line.endswith("\n"):  # partial write; re-read next time
                break
            state["offset"] += len(line.encode("utf-8", "replace"))
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue

            # Subagent traffic lives in its own context window -- ignore it.
            if row.get("isSidechain"):
                continue

            rtype = row.get("type")
            msg = row.get("message") or {}

            if rtype == "assistant":
                usage = msg.get("usage") or {}
                total = (
                    usage.get("input_tokens", 0)
                    + usage.get("cache_read_input_tokens", 0)
                    + usage.get("cache_creation_input_tokens", 0)
                )
                if total:
                    prev = state["ctx_tokens"]
                    state["ctx_tokens"] = total
                    state["peak_ctx_tokens"] = max(state["peak_ctx_tokens"], total)
                    # Safety net: never report over 100% of the inferred window.
                    for w in WINDOWS:
                        if total <= w:
                            state["window_tokens"] = max(state["window_tokens"], w)
                            break
                    # A large drop means the context was rebuilt (auto-compact,
                    # /compact, /clear). The noise and dead hypotheses that drove
                    # the old score are gone -- so is the old score.
                    if prev and total < 0.6 * prev:
                        state["compactions"] += 1
                        state["failures"] = 0
                        state["dir_switches"] = 0
                        state["last_dir"] = None
                        state["tool_output_chars"] = 0
                        state["checkpoint_at_calls"] = state["tool_calls"]
                        state["band"] = "healthy"
                        files.clear()
                for block in msg.get("content") or []:
                    if not isinstance(block, dict) or block.get("type") != "tool_use":
                        continue
                    state["tool_calls"] += 1
                    name = block.get("name", "")
                    inp = block.get("input") or {}
                    fp = inp.get("file_path") or inp.get("notebook_path") or ""
                    if name in FILE_TOOLS and fp:
                        files.add(fp)
                        if name != "Read":
                            edited.add(fp)
                        d = _top_dir(fp, cwd)
                        if d and d != state["last_dir"]:
                            if state["last_dir"] is not None:
                                state["dir_switches"] += 1
                            state["last_dir"] = d

            elif rtype == "user":
                content = msg.get("content")
                is_tool_result = False
                if isinstance(content, list):
                    for block in content:
                        if not isinstance(block, dict):
                            continue
                        if block.get("type") != "tool_result":
                            continue
                        is_tool_result = True
                        body = _text_of(block.get("content"))
                        state["tool_output_chars"] += len(body)
                        if block.get("is_error") or ERROR_PATTERNS.search(body[:4000]):
                            state["failures"] += 1
                # A real user turn = a user row that is not a tool result and
                # not injected machinery.
                if not is_tool_result and not row.get("isMeta"):
                    state["turns"] += 1

    state["files"] = sorted(files)
    state["files_edited"] = sorted(edited)
    return state


# --------------------------------------------------------------------------
# scoring


def metrics(state: dict, cfg: dict) -> dict:
    window = cfg["window_tokens"] or state.get("window_tokens") or WINDOWS[0]
    ctx_pct = 100.0 * state["ctx_tokens"] / window if window else 0.0
    tool_tokens = state["tool_output_chars"] / 4.0
    noise = tool_tokens / state["ctx_tokens"] if state["ctx_tokens"] else 0.0
    calls_since = state["tool_calls"] - state["checkpoint_at_calls"]
    return {
        "ctx_tokens": state["ctx_tokens"],
        "window_tokens": window,
        "ctx_pct": round(ctx_pct, 1),
        "turns": state["turns"],
        "tool_calls": state["tool_calls"],
        "calls_since_checkpoint": calls_since,
        "files_read": len(state["files"]),
        "files_edited": len(state["files_edited"]),
        "tool_output_tokens": int(tool_tokens),
        "noise_ratio": round(min(noise, 1.0), 2),
        "failures": state["failures"],
        "dir_switches": state["dir_switches"],
        "checkpoints": state["checkpoints"],
        "compactions": state["compactions"],
    }


def score(m: dict, cfg: dict) -> tuple[int, list[str]]:
    pen: list[tuple[str, float]] = []

    def add(label, value, cap=None):
        v = max(0.0, value)
        if cap is not None:
            v = min(v, cap)
        if v > 0.5:
            pen.append((label, v))

    add(
        f"context {m['ctx_pct']}% of window",
        (m["ctx_pct"] - cfg["ctx_free_pct"]) * cfg["ctx_weight"],
    )
    add(
        f"{m['failures']} failed/errored tool results",
        (m["failures"] - cfg["failure_free"]) * cfg["failure_weight"],
        cap=40,
    )
    add(
        f"{int(m['noise_ratio'] * 100)}% of context is raw tool output",
        (m["noise_ratio"] - cfg["noise_free_ratio"]) * cfg["noise_weight"],
    )
    add(
        f"{m['files_read']} files touched",
        (m["files_read"] - cfg["files_free"]) * cfg["files_weight"],
        cap=20,
    )
    add(
        f"{m['dir_switches']} switches between areas of the codebase",
        (m["dir_switches"] - cfg["switch_free"]) * cfg["switch_weight"],
        cap=15,
    )
    add(
        f"{m['calls_since_checkpoint']} tool calls since last checkpoint",
        (m["calls_since_checkpoint"] - cfg["calls_free"]) * cfg["calls_weight"],
        cap=15,
    )

    total = sum(v for _, v in pen)
    reasons = [lbl for lbl, _ in sorted(pen, key=lambda x: -x[1])]
    return max(0, int(round(100 - total))), reasons


def band_of(s: int, cfg: dict) -> str:
    if s < cfg["checkpoint_below"]:
        return "checkpoint"
    if s < cfg["watch_below"]:
        return "watch"
    return "healthy"


# --------------------------------------------------------------------------
# modes


def trim_log(path: Path, max_bytes: int) -> None:
    """Keep the newest half of the log once it passes max_bytes."""
    if path.stat().st_size <= max_bytes:
        return
    data = path.read_bytes()
    keep = data[-(max_bytes // 2):]
    nl = keep.find(b"\n")
    tmp = path.with_suffix(".jsonl.tmp")
    tmp.write_bytes(keep[nl + 1:] if nl != -1 else b"")
    os.replace(tmp, path)


def log_calibration(session_id: str, m: dict, s: int, band: str, cwd: str,
                    max_bytes: int) -> None:
    if max_bytes <= 0:
        return
    row = {"ts": int(time.time()), "session": session_id, "cwd": cwd,
           "score": s, "band": band, **m}
    try:
        ROOT.mkdir(parents=True, exist_ok=True)
        with CALIBRATION_LOG.open("a") as fh:
            fh.write(json.dumps(row) + "\n")
        trim_log(CALIBRATION_LOG, max_bytes)
    except OSError:
        pass


def run_hook() -> int:
    cfg = load_config()
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    transcript = payload.get("transcript_path") or ""
    session_id = payload.get("session_id") or "unknown"
    cwd = payload.get("cwd") or ""
    if not transcript or not cfg.get("enabled", True):
        return 0

    st = load_state(session_id, transcript)
    st = consume(st, cwd)
    m = metrics(st, cfg)
    s, reasons = score(m, cfg)
    band = band_of(s, cfg)
    log_calibration(session_id, m, s, band, cwd,
                    int(cfg.get("calibration_max_bytes", 5_000_000)))

    prev = st.get("band", "healthy")
    rank = {"healthy": 0, "watch": 1, "checkpoint": 2}
    escalated = rank[band] > rank[prev]
    stale = (
        band == "checkpoint"
        and m["tool_calls"] - st.get("last_nudge_calls", 0) >= cfg["renudge_every"]
    )
    st["band"] = band
    should_nudge = escalated or stale
    if should_nudge:
        st["last_nudge_calls"] = m["tool_calls"]
    save_state(session_id, st)

    if not should_nudge or band == "healthy":
        return 0

    why = "; ".join(reasons[:3]) or "accumulated session state"
    if band == "checkpoint":
        text = (
            f"[context-manager] Session health {s}/100: CHECKPOINT RECOMMENDED. "
            f"Main drivers: {why}. "
            "Invoke the context-manager skill now: write a checkpoint, then continue "
            "in a fresh session rehydrated from it. If you judge the session still "
            "coherent, say so explicitly and continue."
        )
    else:
        text = (
            f"[context-manager] Session health {s}/100, degrading. "
            f"Main drivers: {why}. "
            "Consider a focused compaction, or delegating the next read-heavy step "
            "to a subagent instead of pulling it into this context."
        )

    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": text,
        },
        "systemMessage": f"context-manager: health {s}/100 ({band}): {why}",
    }))
    return 0


def latest_transcript(cwd: str) -> str | None:
    slug = "-" + re.sub(r"[^A-Za-z0-9]", "-", cwd).strip("-")
    d = HOME / ".claude" / "projects" / slug
    if not d.is_dir():
        return None
    files = sorted(d.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    return str(files[0]) if files else None


def run_report(transcript: str | None, session_id: str | None, as_json: bool) -> int:
    cfg = load_config()
    cwd = os.getcwd()
    # A session id identifies its transcript uniquely across every project, so
    # prefer it over the cwd guess -- the shell's cwd often drifts away from the
    # directory the session was started in.
    if session_id and not transcript:
        hit = next((HOME / ".claude" / "projects").glob(f"*/{session_id}.jsonl"), None)
        transcript = str(hit) if hit else None
    transcript = transcript or latest_transcript(cwd)
    if not transcript or not Path(transcript).exists():
        print("No transcript found. Pass --transcript PATH.", file=sys.stderr)
        return 1
    # Report is read-only: parse from scratch into a throwaway state.
    st = blank_state(transcript)
    if session_id:
        saved = load_state(session_id, transcript)
        st["checkpoint_at_calls"] = saved.get("checkpoint_at_calls", 0)
        st["checkpoints"] = saved.get("checkpoints", 0)
    st = consume(st, cwd)
    m = metrics(st, cfg)
    s, reasons = score(m, cfg)
    band = band_of(s, cfg)

    if as_json:
        print(json.dumps({"score": s, "band": band, "reasons": reasons,
                          "transcript": transcript, **m}, indent=2))
        return 0

    icon = {"healthy": "🟢", "watch": "🟡", "checkpoint": "🔴"}[band]
    print(f"{icon}  Session health: {s}/100  ({band})")
    print(f"    context        {m['ctx_pct']}%  ({m['ctx_tokens']:,} / {m['window_tokens']:,} tok)")
    print(f"    tool output    {m['tool_output_tokens']:,} tok  ({int(m['noise_ratio']*100)}% of context)")
    print(f"    turns / calls  {m['turns']} user turns, {m['tool_calls']} tool calls "
          f"({m['calls_since_checkpoint']} since checkpoint)")
    print(f"    files          {m['files_read']} touched, {m['files_edited']} edited, "
          f"{m['dir_switches']} area switches")
    print(f"    failures       {m['failures']}")
    if reasons:
        print("    drivers        " + "; ".join(reasons[:4]))
    return 0


def run_checkpoint_done(session_id: str) -> int:
    """Called after a checkpoint is written: reset the 'since checkpoint' counters."""
    p = state_path(session_id)
    if not p.exists():
        print(f"No state for session {session_id}", file=sys.stderr)
        return 1
    st = json.loads(p.read_text())
    st["checkpoint_at_calls"] = st.get("tool_calls", 0)
    st["checkpoints"] = st.get("checkpoints", 0) + 1
    st["failures"] = 0
    st["dir_switches"] = 0
    st["band"] = "healthy"
    save_state(session_id, st)
    print(f"Checkpoint recorded (#{st['checkpoints']}).")
    return 0


def run_calibrate(min_rows: int) -> int:
    if not CALIBRATION_LOG.exists():
        print("No calibration data yet.", file=sys.stderr)
        return 1
    rows = []
    for line in CALIBRATION_LOG.read_text(errors="replace").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    if len(rows) < min_rows:
        print(f"Only {len(rows)} rows logged; want >= {min_rows} for a useful read.")
    sessions: dict[str, list] = {}
    for r in rows:
        sessions.setdefault(r.get("session", "?"), []).append(r)

    print(f"{len(rows)} samples across {len(sessions)} sessions\n")
    buckets: dict[int, list] = {}
    for r in rows:
        b = int(r.get("ctx_pct", 0) // 5 * 5)
        buckets.setdefault(b, []).append(r)
    print("ctx%   samples  avg failures  avg noise  avg files  avg score")
    for b in sorted(buckets):
        rs = buckets[b]
        n = len(rs)
        avg = lambda k: sum(r.get(k, 0) for r in rs) / n  # noqa: E731
        print(f"{b:3d}-{b+4:<3d} {n:7d}  {avg('failures'):12.1f}  "
              f"{avg('noise_ratio'):9.2f}  {avg('files_read'):9.1f}  {avg('score'):9.1f}")
    print("\nPer-session peaks (where did each session end up?):")
    for sid, rs in sorted(sessions.items(), key=lambda kv: -max(r.get("ctx_pct", 0) for r in kv[1]))[:15]:
        peak = max(rs, key=lambda r: r.get("ctx_pct", 0))
        print(f"  {sid[:8]}  peak {peak.get('ctx_pct')}%  "
              f"failures {peak.get('failures')}  files {peak.get('files_read')}  "
              f"low score {min(r.get('score', 100) for r in rs)}")
    print("\nPair this with your own A/B/C/D quality ratings per session to find "
          "which signal actually predicts degradation for you.")
    return 0


def run_uninstall() -> int:
    """Remove a legacy settings.json hook; the plugin's hooks.json owns it now."""
    settings = HOME / ".claude" / "settings.json"
    if not settings.exists():
        print(f"No {settings}; nothing to uninstall.")
        return 0
    try:
        cfg = json.loads(settings.read_text())
    except (json.JSONDecodeError, OSError) as e:
        print(f"could not read {settings}: {e}; remove the context_health.py "
              "PostToolUse hook by hand", file=sys.stderr)
        return 1
    hooks = cfg.get("hooks", {})
    entries = hooks.get("PostToolUse", [])
    marker = "context_health.py"

    kept = []
    for entry in entries:
        hs = [h for h in entry.get("hooks", []) if marker not in h.get("command", "")]
        if hs:
            entry["hooks"] = hs
            kept.append(entry)
        elif not entry.get("hooks"):
            kept.append(entry)
    if len(kept) == len(entries) and all(
            marker not in h.get("command", "") for e in entries for h in e.get("hooks", [])):
        print(f"No context_health.py hook in {settings}; nothing to uninstall.")
        return 0
    entries[:] = kept
    if not entries:
        hooks.pop("PostToolUse", None)
    if not hooks:
        cfg.pop("hooks", None)

    backup = settings.with_suffix(".json.cm-backup")
    backup.write_text(settings.read_text())
    settings.write_text(json.dumps(cfg, indent=2) + "\n")
    print(f"Removed the context_health.py hook from {settings} (backup: {backup})")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--hook", action="store_true")
    g.add_argument("--report", action="store_true")
    g.add_argument("--calibrate", action="store_true")
    g.add_argument("--checkpoint-done", metavar="SESSION_ID")
    g.add_argument("--uninstall", action="store_true")
    ap.add_argument("--transcript")
    ap.add_argument("--session")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--min-rows", type=int, default=200)
    a = ap.parse_args()

    if a.hook:
        return run_hook()
    if a.report:
        return run_report(a.transcript, a.session, a.json)
    if a.calibrate:
        return run_calibrate(a.min_rows)
    if a.checkpoint_done:
        return run_checkpoint_done(a.checkpoint_done)
    return run_uninstall()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # never break the user's session
        print(f"context_health: {exc}", file=sys.stderr)
        sys.exit(0)
