# Critique on Provider and context proposal
Date: 2026-12-16 | Agent Persona: Compatibility auditor

## 1. Vulnerabilities & Flaws

A catalogue refresh alone silently replaces previously selected or custom
models in both plugin startup and manual refresh. Launch-time parsing of
an effort string proves no runtime support. Without GPT-6.3 metadata, a
loopback custom provider received disabled for persistent and medium for
ultra on both CLI versions. A popup model override also inherits the main
model's effort, potentially sending an unsupported value. Native sandbox
protection must survive any launcher change.

DeepSeek currently replays rendered thinking as content and omits the
required reasoning field on tool rounds. Enabling thinking without changing
that replay is incomplete. A prompt stripped of edit syntax based solely on
English imperative verbs also misses natural Korean followups.

## 2. Suggested Alternatives

Share deliberate legacy handling between load and refresh. Retain custom
IDs and scope changes to confirmed discontinued choices. Qualify actual
launchers against account availability and normalize effort per launched
model. Check a synthetic DeepSeek tool round in addition to model metadata.
Keep a short always-present edit rule or test Korean and followup cases,
retaining proposal-only semantics and all popup read-only restrictions.
