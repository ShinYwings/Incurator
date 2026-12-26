# Retrieval Proposal
Date: 2026-12-26 | Agent Persona: Retrieval

## 1. Core Logic & Implementation
Lexical queries unload Ollama and initialize two unused models. Global fallback loses literal references and source scope. Both reproduce with isolated factories and a restricted workspace. Guard construction by mode, preserve raw question and policy, propagate omitted counts. Compare native batched rank pooling against every formatted passage.

## 2. Pros & Cons
This addresses a reproduced failure without changing storage or model contracts.
The graph reviewer objects to empty native batches and the integration reviewer to assuming that mode gating speeds up hybrid. Local provider output may include padding after its relevance logit.
