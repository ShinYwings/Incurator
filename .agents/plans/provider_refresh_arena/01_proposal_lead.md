# Provider and context proposal: update existing transports

Date: 2026-12-16 | Agent Persona: lead_architect

## 1. Core Logic & Implementation

Keep the shared static catalogue and current provider keys. Use Hydrogen for
Flash-class availability, Sol for everyday requests. Render the current agy
variant from a family and supported effort once per launch in both clients.
Normalize discontinued catalogue choices, preserve valid effort, preserve custom
IDs including fixed variants. Verify actual agy acceptance before deciding how to
handle earlier explicit IDs. No network discovery during a chat. Keep existing
permission boundaries. Update Claude and local recommendations, align DeepSeek
API thinking and image support, qualify Codex flags against installed CLI.

Drop duplicated recent history and tab bodies, retaining full conversation
messages and all included document labels and locators. Emit edit syntax on
edit-likely turns. Keep compact selection, pointer, tool and language rules,
without a duplicate boundary in popup. Respect Knowledge off in popup automatic
vault lookup as well as sidebar, including cached evidence. Keep links, explicit
references, attachments, prior popup questions and read-only answer policy.

## 2. Pros & Cons

One offline inventory is deterministic, but tiers and CLI versions can differ.
Silent model switches, under-detecting a natural edit request, and suppressing
a specifically requested lookup are the high-risk regressions. Test them with
saved settings and realistic rendered messages. No global CLI changes, no
stored schema or prompt-output protocol change.
