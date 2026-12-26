# Critique on Retrieval
Date: 2026-12-26 | Agent Persona: System synthesizer

## 1. Vulnerabilities & Flaws
Lexical queries unload Ollama and initialize two unused models. Global fallback loses literal references and source scope. Both reproduce with isolated factories and a restricted workspace.

## 2. Suggested Alternatives
Keep every candidate. Reject malformed or missing primary scores. Bound local execution to existing token and query contracts. Check native runtime cost independently of provider translation.
