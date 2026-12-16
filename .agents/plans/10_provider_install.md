# v0.82.10 Master Implementation Plan, CI amendment

Date 2026-12-16. Approved through independent review alongside the provider
Arena at ed687541.

## 1. Objective

From [USER_REPORT](../USER_REPORT.md)

- PR #211 CI [dependency review](plans/10_provider_install.md), 2026-12-16.
  Both fresh Ubuntu Python 3.10 environments selected pymupdf4llm==2.0.
  ERROR collecting tests/test_vision_pdf_ingest.py, line 10, import fitz,
  ModuleNotFoundError: No module named 'fitz'. Plugin and version gates passed.

## 2. Explicit Non-Goals

Do not change the PDF processing API, OCR behavior, CI setup or test discovery.

## 3. Strict Quality Conditions & Release Gates

Require real PDF rendering and Markdown conversion in both runtime and fresh
CI installations. Repeat the local suite and all six remote checks.

## 4. Locked Design Decisions (Arena Consensus)

[PyPI](https://pypi.org/project/pymupdf4llm/2.0/) documents an empty 2.0
transition package. The provider reviewer showed that adding PyMuPDF alone
still permits an empty 4LLM. The history reviewer noted direct fitz usage
in both the parser and vision, and the package-guard precedent c670954a.
Both reviewers checked the original 4LLM 0.0.17 wheel and found no support
for the required use_ocr argument. Use the locally verified pair 1.27.2.3
as the floor and stay below 2. Exercise both APIs with a generated PDF.

## 5. Scope Exclusions & Stop Conditions

No production PDFs, schema changes, or migration to the new 2.x API.

## 6. Evidence Ledger

Failed CI runs 49710812770 and 49710806050. Local runtime and development
versions 1.27.2.3. The bounded clean Linux Python 3.10 solve selects 1.28.2.
Rollback remains 912d6fe1. User output.md is untracked and excluded.

## 7. Execution Phases

Document constraints, reproduce missing metadata in a test, update runtime
dependencies, then run local and remote checks. No changes to the stored data.
