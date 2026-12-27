# AGY launch-context probe: isolated project path verified

Date: 2026-09-14. Bounded follow-up to `05_handoff_consensus.md`.

## Initial result (superseded by closure below)

The installed binary does not document a per-launch or project-local MCP
configuration surface. A disposable-directory discovery check did not list
the private server placed in either `.mcp.json` or `mcp_config.json`. This is
evidence about the management command, not proof that every internal runtime
loader ignores these files. Consequently no authenticated sentinel tool call
was attempted: safe isolated server selection was not established.

Actual environment forwarding, simultaneous launch isolation, daemon reuse,
cancellation and subsequent launch behavior remain **unproven**. Do not mark
the Antigravity route ready based on this probe. No application code changed.

## Exact evidence

- Executable: `/Users/shin/.local/bin/agy`, Mach-O ARM64, 178935744 bytes,
  file timestamp September 10 10:53.
- SHA256: `f3671863b53ecef2c45a41673677fe603fbe5d73df33d744feec3e88d5af0199`.
- `agy --help` includes `--project`, `--new-project`, `--sandbox`,
  `--print-timeout`, but no per-call MCP configuration flag.
- `agy mcp add --help` accepts server name/command and static `--env KEY=value`,
  but no project/scope flag. Embedded changelog explicitly describes these
  commands as managing the **user-level** `mcp_config.json`.
- Installed primary documentation, read in full:
  `/Users/shin/.gemini/antigravity-cli/builtin/skills/agy-customizations/docs/mcp_servers.md`.
  It lists only global `~/.gemini/config/mcp_config.json` and enabled-plugin
  `plugins/<plugin_name>/mcp_config.json`. Stdio processes are launched by the
  language server; the documentation does not promise inheritance of the
  invoking CLI's environment.
- Binary strings contain `.mcp.json`, but also a Claude plugin importer and
  `stageClaudeMCPServers`; that string alone does not establish a project-local
  AGY runtime contract. No internal override protobuf field was treated as a
  supported CLI configuration API.
- Created disposable directory `/tmp/incurator-agy-handoff.iHBuTO` with two
  private candidate config files, each defining only
  `incurator-handoff-private-probe` with command `/usr/bin/false`. This harmless
  placeholder tests discovery before introducing an actual sentinel server.
- Ran `agy mcp list` from that cwd with pipeline failure propagation enabled.
  Exit 0, three output lines; exact-name presence check returned
  `private_probe_present=false`. Other registry contents were not printed.

## Scope and remaining verification

No global registry, authentication, provider settings, vault, or production
database was edited. No authenticated provider request was made. No permission
bypass or blanket tool grant was used. The two disposable candidate config
files remain for reproducibility; they contain no credentials or user content.

A successful integration test needs a supported isolated MCP configuration
surface first. With that established, use a stdio server returning only the
single harmless `INCURATOR_CHAT_DIAGNOSTIC_CONTEXT` sentinel, and test real
authenticated calls with two different simultaneous launch values, reused
daemon/server state, cancellation and a fresh subsequent launch. Do not read
or return the rest of the environment. A fake child process inheriting env
cannot close the real CLI-to-language-server-to-MCP gap.

Do not mutate the user's shared registry merely to manufacture test access.
Until a supported isolated route is established, the consensus must retain
this explicit integration gap rather than promising AGY retention coverage.

## Follow-up: documented project-plugin route found

Reading the complete installed `docs/plugins.md` and its referenced
`docs/json_configs.md` establishes a supported project-local route that the
plain-config discovery probe above did **not** exercise:

- Plugins live in `plugins/<name>/` under a customization root, explicitly
  including project `.agents/plugins/`.
- A minimal `plugin.json` with `name` marks a plugin. Its `mcp_config.json`
  supplies MCP servers. Most discovered plugins are enabled by default unless
  their manifest says `disabled: true` or an existing preference overrides it.
- `json_configs.md` explicitly allows `.agents/plugins.json` registration in
  the project root and resolves relative entries from the workspace/repo root.
- Global `plugin enable` is unnecessary for a uniquely named default-enabled
  disposable project plugin. `agy plugin enable --help` is not a help surface:
  it returned `plugin "--help" not found or invalid`; no plugin was enabled.
- `agy agent --help` only documents listing agents. The inspected customization
  documentation provides no automatic conversation/session identifier in MCP
  request `_meta` that could substitute for the explicit launch context.

Therefore the next concrete integration test is a **disposable project plugin**,
not a shared-registry change. Project-plugin discovery, actual sentinel call
and per-launch environment isolation still need execution; they are not proven
by these documentation findings. The earlier statement about no documented
project-local surface applies to standalone MCP config, not this plugin route.

## Real authenticated disposable-project attempts

The root authorized testing the documented plugin route. Created only inside
the disposable directory a `.agents/plugins/incurator-private-handoff-probe/`
manifest and MCP config pointing to `probe.py` there. This minimal JSON-RPC
stdio server reads **only** `INCURATOR_CHAT_DIAGNOSTIC_CONTEXT`, records that
synthetic value plus its own PID to a private observation file on startup, and
exposes `read_handoff_sentinel` returning that value. It does not enumerate
environment variables or read any user file. Configuration carries no static
context env value, so a returned sentinel would test actual inheritance.

`agy plugin validate .agents/plugins/incurator-private-handoff-probe` returned
exit 0 and `mcpServers: 1 processed`.

Two actual authenticated invocations used `--sandbox --disable-slash-commands
--print-timeout 45s --output-format json -p`, a prompt restricted to that single
MCP tool, and explicit instructions to stop if unavailable or denied. No
permission bypass was supplied. The prompt never contained the sentinel value.

1. Launch env `incurator-probe-launch-A`; initial disposable workspace.
   Conversation `1bf1e37a-7259-4392-ad30-a212e915fb4c`, exit 0, provider
   status `SUCCESS`, duration 4.109046 seconds, one turn. Response: the named
   MCP tool is unavailable; stopping as instructed.
2. Initialized Git only in the disposable directory, then added documented
   `.agents/plugins.json` with `entries: [{path: ".agents/plugins"}]` to remove
   ambiguity about repository-root discovery. Launch env
   `incurator-probe-launch-B`; conversation
   `c7596f8c-6f72-4420-9371-f6d14446b1b8`, exit 0, provider status `SUCCESS`,
   duration 3.445112 seconds, one turn. Same unavailable-tool response.

After both invocations, no `observed-*.json` file existed. This independently
corroborates that this private server never started; model prose alone is not
the evidence. The successful provider status means the request completed, not
that the integration passed. The docs/validation path did not result in runtime
MCP activation in this sandboxed print configuration.

Authentication is therefore available, but the project plugin runtime route
remains unresolved. No conclusion about environment forwarding can yet be
drawn, and simultaneous/daemon/cancellation tests would add no information
until the server launches. These attempts supersede the earlier statement
that no authenticated request had been made. Only synthetic probe prompts were
submitted; global config/auth and vault contents remain untouched.

## Closure on 2026-09-14: explicit project binding and bounded tool names

The original temporary directory had disappeared before this retry. Recreated
the synthetic server under `/tmp/incurator-agy-handoff.SiVHhf`, initialized a
private Git repository, and validated its project plugin. The installed binary
now hashes to SHA256
`cabadc15a61944372bede1fdff186701c17467dd9d718e97dc79283055d3c101`.
Earlier synthetic logs show the CLI auto-updated between the first two attempts;
the earlier hash is not a claim about this retry's executable.

The prior attempts' logs establish the correct cwd but bind both conversations
to `default-cli-project`. The documented boolean `--new-project` creates an
explicit project with the synthetic directory as its folder resource. This
caused the MCP process to start. The first discovered tool was then rejected
because the generated name combined plugin, server, and tool names beyond the
64-character limit. Shortening the plugin directory/name to `ihp` and server key
to `probe` yields `mcp_ihp_probe_read_handoff_sentinel` and fixes this separate
tool-injection defect. These two conditions explain why manifest validation
alone was insufficient; no user MCP registry change was needed.

The CLI-created project is `83ff51ca-02d3-40da-92d7-54832b18c15e`; its original
metadata path was
`/Users/shin/.gemini/config/projects/83ff51ca-02d3-40da-92d7-54832b18c15e.json`.
After all probe processes exited, this exact synthetic metadata file was moved
to `/tmp/incurator-agy-handoff.SiVHhf/project-metadata.json` for recoverable
cleanup. No unrelated project record was touched.
This is synthetic project metadata created by the documented CLI, not a change
to the shared MCP registry. Subsequent calls supplied that exact `--project`.
All calls retained `--sandbox --disable-slash-commands --print-timeout 45s`,
JSON output, and a prompt restricting access to the single sentinel tool. No
permission bypass or new permission grant was supplied. Existing CLI permission
settings were left unchanged. The prompt never supplied the sentinel value.

| Launch | Conversation | MCP PID | Independent server observations | Result |
| --- | --- | --- | --- | --- |
| C | `450d3f31-313d-4390-b55a-88678add3c17` | 11866 | start, tools/list, sentinel C | Tool rejected for name length; unavailable |
| D | `c00b5513-1755-4a7b-87f8-c61171a52777` | 11972 | start, tools/list, tools/call, sentinel D | Actual tool returned D |
| E | `bc840fd7-331d-45ed-a457-6e4490e92c56` | 12043 | start, tools/list, tools/call, sentinel E | Actual tool returned E |
| F | `a5f56cb4-ccad-46c7-abab-a4222e7aa6f6` | 12040 | start, tools/list, tools/call, sentinel F | Actual tool returned F |
| G | `09ad5251-eac9-474a-b260-d12b60b97894` | 12064 | start, tools/list, tools/call, sentinel G-cancel | SIGINT during private 30-second response delay; CLI ERROR/interrupted; MCP process gone |
| H | resumed D conversation | 12118 | start, tools/list, tools/call, sentinel H | Fresh process after cancellation returned H, not prior D |

Each value above abbreviates the actual synthetic string
`incurator-probe-launch-<letter>` (G is `incurator-probe-launch-G-cancel`). E/F
were launched concurrently: language-server PIDs 11984/11985 both started at
15:28:16.090759 KST. Their separate MCP PIDs and matching tool-returned values
prove isolation for those simultaneous launches. G's log records interrupt at
15:28:56.800370, and an exact PID process check confirmed its server gone. H's
new language server PID12102 started at 15:29:08.571989 and shut down at
15:29:15.981519; resumed-conversation JSON reports cumulative duration, which
must not be mistaken for this launch's wall time.

Server evidence remains as `observed-<pid>.jsonl` and synthetic-only CLI logs
`launch-c.log` through `launch-h.log` in the private directory. The server reads
only `INCURATOR_CHAT_DIAGNOSTIC_CONTEXT` and records only its value, PID, and
event; it does not read user files or enumerate environment variables. The
configuration contains no static value for that context variable.

**What is now established:** actual authenticated CLI → language server →
project-plugin stdio MCP forwarding, simultaneous print-launch isolation,
cancellation cleanup, and new context on a subsequently resumed conversation.
Every measured print launch created and shut down its own language server.
Therefore this is evidence of process isolation, not evidence about forwarding
through a reused long-lived daemon. No daemon was stopped or reconfigured.

**Implementation boundary:** the current Incurator plugin uses the user's
global registry (`syncAgyMcpConfig`) rather than this private project plugin.
The tested project route proves a supported isolated execution surface and
environment transport through the real CLI; it does not automatically certify
every global-server deployment, external daemon, or OS containment wrapper.
Keep context out of shared static configuration. Actual implementation tests
must exercise its selected configured-server path and containment. No production
vault, application code, authentication setting, retention setting, or shared
MCP registry was edited by this probe.

## Qualification on 2026-12-27 for v0.88.0

The initial real AGY 1.5.31 launch used an isolated Git project, a private
`.agents/plugins/ihp` stdio server and `--new-project --sandbox`. With the
desktop stream-json input and output format, the MCP process received exactly
the synthetic `INCURATOR_CHAT_DIAGNOSTIC_CONTEXT` at initialization and tool
discovery. The account's shared Gemini weekly allowance was exhausted. HTTP
429 prevented a fresh model-driven tool call, so no further inference was
requested. The 2026-09-14 model-driven observation remains historical.

AGY updated itself to 1.6.4 during qualification. Its documented `--no-server`
flag launches an embedded language server independent of an existing shared
server. Two empty stream-json launches without a prompt started language
servers but did not activate the project MCP. The offline verification
therefore used the built-in local `/mcp` view in sandboxed interactive mode,
`--no-server` and the explicitly bound disposable project. The private
server called the real schema 15 backend at `tools/list` with the inherited
launch context. It created and finished one synthetic prompt inside
`PromptLifetime` for the previously saved assistant message. No static
launch identity was placed in the MCP configuration. No user prompt was
forwarded by these five local checks.

| Launch | Language server PID | MCP PID | Evidence |
| --- | --- | --- | --- |
| Single | 42918 | 43109 | Exact session, turn, assistant and launch |
| Concurrent A | 43277 | 43361 | A only |
| Concurrent B | 43278 | 43358 | B only |
| Interrupted after receipt during delayed discovery | 43557 | 43672 | Original receipt preserved and MCP exited |
| Subsequent | 43730 | 43880 | Fresh identity after interruption |

The concurrent launches began four microseconds apart. All five receipts
matched their entire corresponding identity. All five MCP children exited,
and the disposable database held five owners and no producer pins. A fresh
empty database rebuilt the same five complete runs and exact owners from
the accepted synthetic session and its independent receipts. The test left
the shared MCP registry, permissions and the production vault unchanged.

This verifies actual AGY process isolation and the desktop-to-backend
identity format with the local project server. A current model-selected
`tools/call`, a long-lived shared daemon and the user's global registry
were not exercised. The isolated launch avoids reliance on daemon state.
