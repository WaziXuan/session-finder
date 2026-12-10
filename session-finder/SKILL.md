---
name: session-finder
description: Locates and reads the user's own past agent conversations across eight clients — WorkBuddy, ChatGPT Codex, Claude Code, CodeBuddy CLI, Qoder CN, Google Antigravity, DeepSeek Harness and Hermes Agent — on this machine and, if multi-machine sync is on, on the user's other machines, by title, by anything said inside the conversation (full-text), or by session id, then extracts what was actually asked or decided, or picks up where that session left off. Use when the user refers to an earlier conversation ("that session where we analysed X", "find my earlier chat about Y", "what did I ask Codex/Claude/Qoder/Antigravity/DSH/Hermes last week", "continue the session from my other PC", "那个分析 XXX 的会话", "上次那个 session", "找一下我之前的对话", "以前 codex/claude/qoder/antigravity/dsh/hermes 里聊过的", "之前在哪个对话里提到过 XXX", "另一台电脑上聊过的", "接着那个会话干", "连同 linked session 一起读", "和它关联的会话一起读"), shows a screenshot of a session title, or when prior-session context is needed but the built-in conversation search returns nothing.
---

# Session finder

Find a past session across eight local stores, then read only the slice that
matters. Never read a whole transcript into context — files reach 20 MB.

## The eight sources

| key | client | transcript location | title source |
|-----|--------|--------------------|--------------|
| `wb` | WorkBuddy | `~/.workbuddy/projects/<proj>/<id>.jsonl` | `{"type":"ai-title","aiTitle":…}` record |
| `cx` | ChatGPT Codex | `~/.codex/sessions/<Y>/<M>/<D>/rollout-*.jsonl[.zst]` | `~/.codex/session_index.jsonl` → `thread_name` |
| `cl` | Claude Code | `~/.claude/projects/<proj>/<id>.jsonl` | `{"type":"custom-title","customTitle":…}` record |
| `cb` | CodeBuddy CLI | `~/.codebuddy/projects/<proj>/<id>.jsonl` | same records as wb; usually untitled → first prompt |
| `qd` | Qoder CN | `~/.qoder-cn/projects/<proj>/<id>.jsonl` | same records as cl; title from the app's `main.sqlite` (`%APPDATA%/com.qodercn.app.stable`) |
| `ag` | Google Antigravity | `~/.gemini/antigravity/brain/<id>/.system_generated/logs/transcript.jsonl` | `~/.gemini/antigravity/conversation_summaries.db` → `title` |
| `ds` | DeepSeek Harness | `~/.dsh/sessions/<workspace>/session-<id>/session.v4.jsonl.zstd` | `~/.dsh/storages/session_projcache/sessions/<id>.json` → `rows.title.val` |
| `hm` | Hermes Agent | rows in `<hermes home>/state.db` (`%LOCALAPPDATA%\hermes` on Windows, `~/.hermes` elsewhere, or `HERMES_HOME`), mirrored to `<state>/session-finder/hermes/<id>.jsonl` | `sessions.title` in the same db |

`<proj>` is the cwd with `:` and `\` mangled (`D:\Work` → `d-Work` for wb,
`D--Work` for cl). Access to these dot-directories is often denied to an agent's
own file tools — use the script.

## Run it with the right interpreter

Codex compresses most rollouts with zstd, so the script needs `zstandard`.
The script and its venv live only in `~/.workbuddy/skills/session-finder/`; the copies of
this SKILL.md in other clients' skills folders all point there — always use the paths below.

```bash
S="$HOME/.workbuddy/skills/session-finder/scripts/find_session.py"
PY="$HOME/.workbuddy/skills/session-finder/.venv/Scripts/python.exe"   # Windows
# PY="$HOME/.workbuddy/skills/session-finder/.venv/bin/python"          # macOS / Linux
```

(`$HOME` works in PowerShell too; in cmd use `%USERPROFILE%`.)

Without `zstandard` every `.zst` session reports
`session is zstd-compressed and zstandard is not installed` and is skipped.

## Commands

```bash
"$PY" "$S" list                        # all sources, newest first; tags look like cx|01a16eae (cb uses 13 chars: cb|01a179d5-4c09)
"$PY" "$S" list --source cl            # all|wb|cx|cl|cb|qd|ag|ds|hm
"$PY" "$S" find invoice parser         # title + first prompt; title hits weigh 10, body 3
"$PY" "$S" grep docker compose         # full text: every word must occur in the same session
"$PY" "$S" grep "permission denied" --role user --per 5 --context 120
"$PY" "$S" grep PIPESTATUS --deep --host local   # also search tool calls and their output
"$PY" "$S" show "cl|11c4d28c"          # what the human said (default)
"$PY" "$S" show "cx|01a07b55" --role all --grep ffmpeg --head 5
"$PY" "$S" show "cl|11c4d28c" --role all --tail 15 --max-chars 1500   # the last 15 messages: where it ended
"$PY" "$S" files "cl|e04d7a2d"         # files the session touched, most-mentioned first
"$PY" "$S" sync-root                   # where multi-machine sync goes (exit 1 = off, this machine only)
"$PY" "$S" list --subagents            # also list sub-agent runs (hidden by default); same flag on find / grep
```

**Side chats and sub-agents.** Every transcript the clients write is indexed and synced,
linked to the session it belongs to:
- Codex side chats (opened next to a thread) and forks are listed like any session, tagged
  `[side]` / `[fork]` with a `↳ side chat of cx|…` line.
- Sub-agent runs (Claude Code `subagents/agent-*.jsonl`, Codex Guardian reviews and spawned
  agents) are hidden from `list` / `find` / `grep` unless `--subagents`; the parent row says
  `+ N sub-agent(s)`, and `show <parent>` lists their tags at the end.
- A session can name a parent in another client with a `<session id>.parent.json` file next
  to its transcript: `{"src": "cl", "id": "<parent id>", "agent": "ds:impl", "title": "…"}`.
  It is then treated as a sub-agent of that parent, e.g. CodeBuddy runs directed from a
  Claude Code session (ds-director names them `cb|ds-<parent>-<job>-<phase>`).
  An `agent` of `call:<mode>` marks a one-shot CLI call another agent made and got the answer
  back from, not a chat anyone continues: `[call:review]`, `↳ one-shot call (review) made by
  ag|…`, counted as `+ N call(s) to other agents` on the caller. Antigravity's `/claude` and
  `/claude-review` skills leave these on the Claude Code runs they start.
- Qoder CN copies sessions it imported from WorkBuddy / Codex into its own folder. An
  untouched copy is hidden like a sub-agent (`[import]`, `↳ Qoder's imported copy of cx|…`)
  so a search does not hit it twice; once you go on talking in Qoder it is listed as
  `[continued]`. Qoder side chats are `[side]`, automation runs are hidden as sub-agents.
- Antigravity side chats ("Side Question") are `[side]` of the conversation they were opened from.
- Claude Code's `/btw` side questions are never written to disk, so they cannot be found.

**Sessions that read other sessions.** When a session runs this script's `show <tag>` or
`files <tag>` in one of its own tool calls, the two are linked both ways, on every machine,
with no extra step: the reader's index entry keeps the tag it read (`refs`), and the target
finds its readers by looking those up.
- `list` / `find` rows say `→ read N session(s) · ← read by M session(s)`.
- `show` ends with the sessions this one read (`→`) and the sessions that read it (`←`),
  each with its tag and when it was read. Follow either with `show <tag>`; no need to
  `grep` for which session an earlier one looked at.
- A tag without `@HOST` means the reader's own machine. A tag from another machine that is
  not synced yet is listed as `(not in the index)`.
- Only commands count, not text that quotes them, so reading a transcript that mentions
  `show cl|…` does not create a link.

**Which one**: remember the title or the first question → `find`; remember only
something that was discussed → `grep` (sessions ranked by hit count, each hit with
80 chars of context on each side; then `show --grep` for more); looking for a command
the agent ran or a file it read → `grep --deep`. `grep` is case-insensitive substring
matching and handles CJK as-is. A full local pass takes about 2 s.

`show` accepts `wb|` / `cx|` / `cl|` / `cb|` / `qd|` / `ag|` / `ds|` / `hm|` prefixes or a bare id prefix (searched
across sources; several matches are listed). Defaults: `--role user --head 20
--max-chars 600`, always truncated. `find` with a quoted multi-word argument matches the
phrase (+6) and the separate words.

The index cache is `%LOCALAPPDATA%\session-finder\index.json` (`~/.cache/session-finder/`
elsewhere), invalidated per file by (mtime, size); delete it to force a rebuild.

## Continue / inherit a session

Locate the tag with `find` / `grep`, then run `show '<tag>' --handoff` (MCP, if supported: `show_session` with `handoff: true`). It returns the first request, recent user turns and latest dialogue once each, with omission counts. Past approvals are not current authorization.

If an important decision is missing, use `show '<tag>' --role all --grep <word>` or widen the user and dialogue windows explicitly. Use `files '<tag>'` only when a file matters, and check its live path before acting.

**Linked sessions — only when the user asks.** `show` ends with the sessions this one read
(`→`) and the sessions that read it (`←`), see "Sessions that read other sessions" above.
- The user did not mention them: read only the session they named. If the footer lists
  links, say so in one line ("it read 2 sessions; 1 later session continued from it — read
  them too?") and do not read them yourself.
- The user says "with its linked sessions", "连同 linked session", "和它关联的会话一起读",
  "顺着链接读" or the like: also
  - go back (`→`): for each session it read, `show <tag> --role all --tail 8 --max-chars 800`
    — its end and conclusions only, never the whole thing. Repeat on their `→` lists, at most
    3 levels back, skipping any tag already read;
  - look forward (`←`): the work may have moved on in a later session, so the one you were
    given can be out of date. Read its newest reader the same way, then that session's newest
    reader, and so on until a session has no reader left — at most 3 levels forward, skipping
    any tag already read. The last session on that chain holds the latest state. Older
    readers only if the user wants them;
  - then tell the user which sessions you followed (tag + one line each) and which one holds
    the latest state, before carrying on from there.

A session on another machine may still be in progress: the synced copy lags a few
minutes (pushes at most every 5 min, plus the sync client's own delay), so say how
recent your view is. Tool calls and reasoning don't come along; use `--deep` / `--grep` when needed.

## Other machines (optional SessionSync)

Off by default. When `sync-root` prints a folder (set by the installer's `-Sync` /
`--sync`, by `sync-root <folder>`, or by `SESSION_SYNC_ROOT`), each machine runs
`find_session.py watch` in the background (Windows: scheduled task `SessionFinderSync`;
Linux: systemd --user `session-finder-sync`). The watcher scans every 15 s and pushes a
session once it has been quiet for 60 s, or every 5 min while it keeps changing, plus a
full pass every 30 min. Target: `<SessionSync>/<COMPUTERNAME>/{wb,cx,cl,cb,qd,ag,ds,hm}/…` plus an
`_index.json` (titles, first prompts, mtimes, chunk lists, parent links). Sub-agent and
side-chat transcripts are pushed too. Deleting a session locally does not remove it there.

Uploads are incremental within a file: a jsonl session only grows, so each push is
just the appended tail, saved as `<file>.jsonl.NNN.zst` (cut at a line break).
`show` / `files` read the chunks in order. A rewritten file (shorter, or changed
before the last offset) is re-pushed from scratch; 20+ chunks are merged into one
once the session goes quiet. Finished Codex `.jsonl.zst` rollouts are copied whole.

- `list` / `find` merge local sessions with every *other* machine's index; rows from
  them are tagged `cl@LAPTOP|xxxxxxxx`. Only the small index is read, so cloud
  placeholders stay undownloaded until you `show` / `files` that session.
- `--host local` = this machine only; `--host LAPTOP` = one machine's synced copy.
- `show "cl@LAPTOP|11c4d28c"` reads the synced file (the sync client downloads it on open).
- Everything a search reads lives in `<SessionSync>/_search/<HOST>/`: `index.json`
  plus one `<src>/<id>-<hash>.txt.zst` per session — its dialogue only (user +
  assistant text, no tool calls/output; ~1.6 MB per machine). Keep `_search` available
  offline; raw chunks under `<SessionSync>/<HOST>/` can stay on-demand. `grep` reads the
  text files; `show`, `files` and `grep --deep` read raw chunks of that one session.
- This machine's own synced folder is skipped; local files are fresher.
- Linux without a sync client: mirror the folder with rclone and set `SESSION_SYNC_RCLONE`
  to the remote path; the watcher pushes what it writes with `rclone copy` (saved in
  `~/.cache/session-finder/rclone_remote`; failed uploads queue in `rclone_pending.json`).
- Run `"$PY" "$S" sync` to push now. Log: `sync.log` in the state folder; per-file upload
  offsets: `sync_state.json` next to it (delete it to force a full re-push).

## Redaction (optional, sync users only)

A `<SessionSync>/_redact.json` makes every machine scrub secrets from what it writes to the
sync folder — raw chunks, dialogue extracts, index titles. Local transcripts are not touched.

```json
{"tags": {"<first 8 hex of sha256(secret)>": "<name>"}, "patterns": true}
```

- `tags` holds hash prefixes only, never the secrets; a matching token becomes `<vault://name>`.
  Add one with `"$PY" "$S" redact-add <name>` — the **user** types the value (no echo); never
  ask them to paste it into the chat, and never compute a tag with an online tool.
  Values under 8 characters are refused. `_redact.example.json` in the repo shows the format.
- `patterns: true` also blanks generic shapes: `user:password@` in URLs, `ss://` / `vmess://` /
  `ssr://` credentials, private keys, JWTs, `ghp_` / `sk-` / `tskey-` style tokens.
- When the file appears or changes, each machine rewrites its own already-pushed files in place
  on its next sync (same names, so indexes and offsets stay valid). A machine that keeps no local
  copy of its folder (rclone push) is done from elsewhere: `"$PY" "$S" redact-cloud --host <NAME>`.
  `redact-cloud --all --dry-run` counts what is still left.
- If the file exists but can't be read, or was applied before and is gone, sync refuses to push
  rather than push unredacted (log line says so).
- Copies already in the sync service's version history / recycle bin are not reached by this.

## Auto-update (sync users only)

The installed script checks `<SessionSync>/_install/session-finder/scripts/find_session.py`
on every run (the watcher every 10 min). If its `VERSION` is higher and the file is
complete (last line `# end of find_session.py`), it replaces itself, copies the new
SKILL.md into the `~/.workbuddy`, `~/.claude`, `~/.codex`, `~/.codebuddy`, `~/.qoder-cn`
skills and Antigravity's `~/.gemini/config/skills`, and reruns the same command — you may see `(session-finder 已从同步文件夹自动更新：A -> B)` on
stderr; just use the output. `publish.ps1` in the repo puts a new version there.
Set `SESSION_FINDER_NO_UPDATE=1` to skip the check.

## Per-source quirks worth remembering

**WorkBuddy (`wb`)**
- The UI title exists only as `ai-title` records inside the jsonl.
- The human's words are wrapped in `<user_query>…</user_query>` behind ~9 KB of
  `<user_info>` / `<identity_context>` / `<system-reminder>`; the first user record is not the question.
- Record types: `session-meta`, `ai-title`, `file-history-snapshot`, `reasoning`,
  `function_call`, and `message` with a `role`. Only records with `role` are dialogue.

**Codex (`cx`)**
- Most rollouts are `.jsonl.zst`, streamed and read line by line.
- `payload.id` equals the UUID at the end of the file name; one `session_id` can have
  several rollouts (Guardian review, sub-agents) whose ids differ only in the second
  half, so 8-char prefixes collide — the script prints full ids; use a longer prefix.
- Only `{"type":"response_item","payload":{"type":"message","role":"user"}}` is the human;
  the same shape with `role=developer` is system prompt and is filtered.
- `session_index.jsonl` covers about half the sessions; the rest fall back to the first 50 chars of the first prompt.
- Many rollouts are not human conversations: Codex's approval reviewer writes
  `Guardian review` sessions starting "The following is the Codex agent history…", with
  `source.subagent` and `parent_thread_id` in `session_meta`. They are kept but hidden as
  sub-agents, or they would drown every search.
- A side chat is a rollout with `forked_from_id` whose first user record is "Side conversation
  boundary." (filtered); the parent's history is referenced, not copied in.
- `archived_sessions/` is read as well as `sessions/`.
- The first user message is often an injected `# AGENTS.md instructions for <dir>`; skipped.

**Claude Code (`cl`)**
- Title: the last `custom-title` in the file, else `summary`, else `last-prompt` / `agent-name`.
- Tool results are also `{"type":"user"}` with `tool_result` content blocks — skipped,
  or "what the user said" fills up with command output.
- Sub-agent transcripts live in `<project>/<parentId>/subagents/agent-<id>.jsonl` (+ `.meta.json`
  with `agentType` / `description`, used as the title); tags are `cl|agent-xxxxxxxx` (14 chars).
  A forked session can carry a copy of the same sub-agent; `show` then reads the newest copy.
- `cwd` is often missing; it's recovered from the directory name (`D--Work` → `D:\Work`).

**Google Antigravity (`ag`)**
- The IDE writes a plain jsonl mirror of the dialogue to
  `~/.gemini/antigravity/brain/<id>/.system_generated/logs/transcript.jsonl`;
  `USER_INPUT` is the human, `PLANNER_RESPONSE` is the model. Older turns are
  checkpointed into `chunks/transcript/*.jsonl` and repeated in the live file —
  duplicates are dropped by raw line, so a long chat is read only once.
- Titles, previews, workspace folder (`workspace_uris`), parent links and agent
  names live in `~/.gemini/antigravity/conversation_summaries.db` and change
  without touching the transcript, so they are re-read on every pass. A nested
  conversation with a `parent_conversation_id` is hidden under its parent unless
  `--subagents` is given.
- A side chat ("Side Question" opened next to a conversation) has no
  `parent_conversation_id`; its owner is in the `conversation_parents` table, so it is
  listed as `[side]` with a `↳ side chat of ag|…` line, like Codex and Qoder side chats.
- The promoted prompt is wrapped in `<USER_REQUEST>` followed by injected host
  metadata; `show` gives you only the human's text.
- `conversations/<id>.db` is the raw step store (protobuf blobs in `steps`). It is
  indexed only when the jsonl log is missing, decoded for step types 14 / 15, and
  never pushed to the sync folder — a SQLite blob cannot be redacted safely.

**DeepSeek Harness (`ds`)**
- Sessions are zstd-compressed JSONL event streams, not plain dialogue: read them
  with the script (the skill venv has `zstandard`).
- The human's words are `goal/change` with `operation=create` → `data.goal.objective`,
  or `user/message` whose `data.source.kind` is `user`. Other `user/message` records
  (runtime-context, skill-catalog, time-context, tool-jobs, dsh-mcp) are injected
  context and must not be indexed as prompts.
- `assistant/message` → `data.message.content`; both `text` and `reasoning` blocks
  hold useful answers, while `tool-call` blocks do not.
- Titles and cwd are mirrored in `session_projcache`; `Greeting` is a common
  auto-title, so prefer the first user line when it looks generic.
- DSH uses the CodeBuddy skills folder (`~/.codebuddy/skills/`), which is already
  covered by the installer's shared skill directories.

**Hermes Agent (`hm`)**
- Every conversation is rows in one live SQLite file, `state.db` (tables `sessions` and
  `messages`, WAL mode). The script opens it read-only (`mode=ro`, `query_only`) for one
  short pass and never writes or waits on it, so a running Hermes is not blocked.
- Each pass mirrors every session that has messages to
  `%LOCALAPPDATA%/session-finder/hermes/<id>.jsonl` (one header record, then the active
  messages in id order), rewritten only when the session changed. The mirror is what
  gets indexed, grepped and synced; its mtime is the last message's time.
- Dialogue = `user` / `assistant` messages with text; `tool` rows and tool-call-only
  assistant rows are skipped, as is the compressed summary that opens a continuation.
- `parent_session_id`: a `delegate_task` run (`source = subagent`) hangs under its
  parent like a sub-agent; a session continued after context compression is listed
  normally as `[compressed]`, one started after `/new` as `[next]`, both linked back.
- Ids are `local-<64 hex>` (CLI), 12 hex (web UI) or `<yyyymmdd>_<hhmmss>_<6 hex>`
  (delegate_task runs, gateway). Tags use 14 characters for the first and the whole id
  for the last (runs started together share everything but the hex end);
  `show <6 hex>` also finds such a run by its hex end alone.
- A delegated run's title is the first line of its goal (the `TASK:` part of the
  prompt), always marked `[subagent]`; Hermes' own `Subagent: CONTEXT: #3` is dropped.

## Output discipline

- `list` / `find` / `grep` to get the id, then `show --grep` / `--tail` for the slice; write
  only the conclusion back.
- Conclusions worth keeping go into a report file, not raw transcript in the chat.
