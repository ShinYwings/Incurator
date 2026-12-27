# RELAY

**IDLE** on master. v0.88.0 shipped in PR #233, merge 1021d74f.
Schema 15 and full desktop runtime installed on Mac and Linux after
verified recovery rehearsals. Both retain private backups under
`.cache/release-088/database14`. The Mac desktop was reloaded. Linux
Obsidian was closed after its pre-upgrade auto-sync. Syncthing resumed.
Linux had no local search index before adoption. No reindex was performed.
Keep the user’s local files and current settings. See ROADMAP.md for F6.

### Update (2026-12-27, Codex, Linux reindex)

Active fix/unicode-index in Incurator-unicode-index. The user approved
reindexing Linux only, comparing retrieval across devices and checking
sync. A production full text comparison found 345 shortened bodies.
Plan 30. Keep both user workspaces intact. The current vector pass can
continue while fixing hydration, then reuse only validated current rows.
Review 30b in progress on PR #234. Verify source identity, anchors and short aliases.

Plans 30, 30a and 30b archived at 3a7dd0db. Verify both device builds,
Linux reindex, sync and comparative retrieval after merge.

Review 30c on PR #234 covers Markdown metadata isolation and code roles.
Plan 30c archived at 6278c4ad. Retain existing workspace settings on both hosts.
