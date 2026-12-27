# Adopting schema 15

Upgrade all participating clients together. Stop writers, background sync
and agents on all devices. Back up each machine separately. A normal open
of a schema 14 database refuses to upgrade it. Never edit the version stamp.

Older schema 14 installations can have job counters after the timestamps.
Both official layouts are accepted without rewriting jobs or events.
Install the full plugin on each device even if Syncthing already copied
the JavaScript bundle. Sync rules can exclude the native dependencies.

**First upgrade from v0.87.x or earlier**

The old Obsidian update button omits the native session lock. Install the
complete v0.88.0 or later build in every vault on every device. For vaults
outside the deployment performed by `./setup.sh`, run this command from the
built checkout with the actual plugin path.

```bash
node plugin/install-native.cjs plugin "/path/to/vault/.obsidian/plugins/incurator-obsidian-agent"
```

Keep writers stopped through adoption. If the native runtime is unavailable
after reload, reinstall the full plugin and leave `.curator/sessions.json`
intact.

1. Run `wiki db migrate --backup-dir /private/new-directory` with the
   intended vault selected. This rehearses the migration on a copy, checks
   diagnostic provenance and saved chat ownership, and leaves the original
   database at version 14. Use a new, machine-local directory outside the vault.
2. Inspect the counts and unresolved historical links. Run the command with
   a different new backup directory and `--apply` to perform adoption. Each
   invocation retains a pre-change SQLite snapshot and session files. It
   does not reindex notes, discard history or rewrite existing messages.
3. Check `wiki status --json`, the active plugin and the saved chat list.
   Upgrade each peer before resuming sync and create fresh exports. Keep
   old snapshots separate. A legacy sync file needs a schema 14 reader
   and a private database upgrade before it can be re-exported.

If verification fails, keep writers stopped. A failed transaction rolls back
the schema. For rollback before any new writes, preserve the failed state,
move its SQLite file and sidecars together to a separate directory, restore
the verified snapshot and matching session state, and return to the previous
backend and plugin. Once new writes have happened, use a separate recovery
copy and reconcile the changes before replacing anything. Protect the backup
like the vault because it includes private chats and diagnostics.

Adoption refuses an external view, trigger or foreign key that depends on
the rebuilt prompt table. Preserve and review such extensions before upgrading.
The report counts legacy feedback events that also used the same generated
event ID as a nonexistent LLM call. The conversion retains the feedback event
and clears only that redundant link. Other missing historical links remain
unresolved. No synthetic prompt records are created.

Migration stops if an artifact has an invalid or missing diagnostic, a peer
conflict lacks its canonical chat store, or session bytes change during adoption.
Resolve the mismatch using the original device and rehearse again. Deleting
a chat ends its ownership. The next confirmed `wiki gc run` can reclaim its
verified receipt files even with age-based pruning off. Preview the bytes
with `wiki gc plan`. Unknown files and receipts for existing chats are kept.
