# Local session writer lock

Backend and desktop plugin writers acquire the same stable machine-local lock
file before reading session state and keep it through the complete durable
read/merge/write operation. Acquire this lock before opening a DB transaction.
The caller supplies an absolute path inside a trusted machine-local directory;
all writers for one vault must use that identical path. The lock file is never
unlinked, replaced or synchronized. Its parent must already exist. Symlinks,
nonregular files and unexpected native errors refuse the operation.

Python `locked_session(path)` is a synchronous, non-reentrant context manager.
TypeScript `withSessionLock(path, action, {loadNative})` is async and
non-reentrant. The loader must return the verified installed
fs-native-extensions 1.4.0 binding; it is injected by the artifact installer,
not resolved from a working directory. Only nonblocking `tryLock` is used;
contention waits asynchronously in TypeScript. No age or heartbeat allows a
second writer to bypass a live owner. Native loading failure never permits an
unlocked write. Descriptors are closed on success and exception, and are not
inherited across exec. A process crash releases its kernel lock. Forking while
holding the lock is unsupported: callers must not fork inside the critical
section, since inherited open-file descriptions can prolong its lifetime.

macOS uses whole-file `flock`. Linux uses `F_OFD_SETLK`, offset zero, length
zero (through EOF including future extension), with a verified LP64 native
`struct flock` layout. Unsupported layouts/constants fail explicitly. Windows
uses `LockFileEx`/`UnlockFileEx`, offset zero and length 2^64−1. Native errors
other than documented contention propagate. This is an exclusive lock even
when the guarded operation only appears to read: it may reconcile ownership.

The primitive protects cooperating local writers; a trusted parent directory
and stable inode are prerequisites. It does not serialize another machine's
file synchronization or provide atomicity between JSON and SQLite by itself.
Session revision reconciliation and receipt publication provide those higher
level guarantees. Cross-platform release qualification must exercise the actual
shipped Node binding against Python in independent processes on each target.

## Installed native runtime

The build pins fs-native-extensions 1.4.0 and copies its complete published
runtime dependency closure, including licenses and all six desktop prebuilds,
into `native-runtime/<sha256>/node_modules`. A deterministic
`native-runtime.json` records every relative file and SHA-256, supported targets
and Node-API minimum 8. The digest identifies the sorted file inventory. Builds
embed that identity in main.js. Loading checks the embedded identity against the
installed manifest, all recorded bytes, the active platform/architecture and
Node-API level before resolving the preserved package loader by absolute path.

Build deployment, setup, wiki init and the plugin updater use the same installer.
It validates all source entry files and runtime bytes first, stages the runtime
under its content identity, then replaces entry files using sibling temporary
files. It never overwrites an existing native runtime directory: a matching
directory is verified and reused; a mismatch fails. Older directories remain
because a running Windows process may still have their DLL loaded. Entry-file
replacement is individually atomic, not a filesystem-wide transaction; runtime
identity and the existing main.js/manifest activation checks reject a mixed or
interrupted activation before session writes. The manifest activates before
main.js, which is replaced last. Failed staging cannot change main.js.

The installer is available as `node plugin/install-native.cjs SOURCE DEST`.
It does not use repository node_modules at runtime or the process working
directory. Packaging tests must load an isolated installed copy and reject
tampering/missing files before entry activation. A successful build does not
constitute the six-platform runtime qualification.

## Release verification and saved-chat handoff

The lock file lives under `~/.incurator/session-locks/` with the lowercase
SHA-256 of the UTF-8 real vault root and a `.lock` suffix. The plugin holds
the same lock as Python across its canonical preflight, reconciliation of
conflict snapshots, evidence adoption and final save. Every successful
submission records its assistant ID and turn ID before launching a provider.
CLI launches carry a fresh `INCURATOR_CHAT_DIAGNOSTIC_CONTEXT` environment
value, direct tool calls carry request-local `_meta["incurator/chat-diagnostics"]`,
and neither value is inserted into model text. A receipt only attaches to a
matching accepted session, turn and assistant. Terminal session IDs dominate
all candidates. Missing or damaged evidence cannot be used to invent a link.

Native dependencies can hide `package.json` behind a package export map.
The builder finds each installed dependency through its exported entry and
checks the owning package name before copying the pinned transitive closure.
It hashes paths in ordinal order regardless of locale. Every install path
uses the verified installer. The desktop CI matrix loads installed prebuilds
for both architectures on each supported operating system and exercises
contention and death release against Python in independent processes.

### Reconciliation and delivery

A writer resolves the vault's real path, hashes its UTF-8 bytes with SHA-256
and uses the lowercase digest plus `.lock` in `~/.incurator/session-locks`.
Request-scoped MCP metadata under `incurator/chat-diagnostics` or the process
variable `INCURATOR_CHAT_DIAGNOSTIC_CONTEXT` binds a version-1 launch to a
vault, session, assistant message and turn. These are transport fields outside
the model tool schema. Revalidate under the lock. Never take a path supplied
by a tool as authority for a different vault. Atomic JSON receipts live at
`.curator/session-evidence/<session>/<turn>/<operation>.json`. They contain
the saved identities and complete diagnostic rows keyed by trace ID. Read
the accepted session before indexing a receipt. Missing session state never
authorizes GC of its known owners. Session revision order compares the time,
message count and revision ID, with a deterministic legacy message digest.

### Desktop launch and cleanup

For saved Antigravity chats the desktop probes the resolved executable's
`--help` within the existing OS sandbox. A successful probe advertising
`--no-server` enables an isolated language server for that launch. Cache by
executable identity and timestamps, invalidate on upgrade and keep the old
command for older versions or failed probes. Popovers and unscoped calls do
not run this probe. Codex shell access denies the evidence subtree as well as
session files with Knowledge both on and off. Only IDs are linked from
messages. A saved diagnostic expands as plain text in the UI without adding
its contents to any future model prompt.

Receipt adoption preserves the prior revision key and timestamp. A label
alone cannot extend chat retention or regress the accepted DB witness. A
manual deletion commits a terminal tombstone. Only the backend, which owns
the complete evidence codec, collects the associated files following a
durable deletion. A failed or merely queued save cannot trigger cleanup.
Recovery from unreadable inputs disables writes and preserves the source
data. Native lock failures never fall back to an unlocked save.

Long-lived direct MCP connections discard any inherited or configured
`INCURATOR_CHAT_DIAGNOSTIC_CONTEXT`. A per-call metadata object is their only
source of saved-turn identity. Generated provider configurations also strip
the reserved variable before binding an individual launch. The optional
`wiki init` build requires the source checkout's `plugin/install-native.cjs`
entry point. An unrelated directory named `plugin` is insufficient.

A session must have an explicit message array, well-formed turn and
revision IDs when present, finite timestamps and a list of nonempty strings
for explicit trace links. The desktop and backend reject an invalid winner
before replacing any saved ownership. An accepted link without a local
diagnostic remains a candidate for a later sync. It cannot pin a missing
record. The cleanup command counts the actual receipt bytes removed by both
age-based pruning and previously confirmed manual deletions, once per file.
