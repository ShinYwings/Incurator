import { describe, it, expect } from "vitest";
import {
  prepareCuratorContextPack,
  escapeAttribute,
  truncateForProviderContext,
  formatPdfWindow,
  formatOutline,
  formatRagHits,
  formatIncuratorHits,
  formatCuratorContextPack,
  formatCuratorQueryResult,
  formatVaultLocatorWikilink,
} from "./providerContextFormat";

describe("providerContextFormat", () => {
  it("escapeAttribute escapes &, \", <", () => {
    expect(escapeAttribute('a & b "c" <d>')).toBe("a &amp; b &quot;c&quot; &lt;d>");
  });

  it("truncateForProviderContext appends marker only when over limit", () => {
    expect(truncateForProviderContext("short", 10)).toBe("short");
    expect(truncateForProviderContext("0123456789X", 10)).toBe("0123456789\n[...truncated]");
  });

  it("formatPdfWindow renders page headers", () => {
    const out = formatPdfWindow([
      { pageNum: 3, text: "alpha" },
      { pageNum: 4, text: "beta" },
    ]);
    expect(out).toBe("### Page 3\nalpha\n\n### Page 4\nbeta");
  });

  it("projects a page only after clipping its original visible excerpt", () => {
    const page = { pageNum: 8, text: "x".repeat(3000) + "HIDDEN" };
    const out = formatPdfWindow([page], (source, excerpt) => {
      expect(source).toBe(page);
      return "[prefix quoted]" + excerpt.slice(2999);
    });
    expect(out).toBe("### Page 8\n[prefix quoted]x\n[...truncated]");
  });

  it("formatOutline indents by level and includes page", () => {
    const out = formatOutline([
      { title: "Intro", level: 0, pageNum: 1 },
      { title: "Sub", level: 1, pageNum: 2 },
    ]);
    expect(out).toBe("- Intro p.1\n  - Sub p.2");
  });

  it("formatRagHits respects topK and shows score", () => {
    const hits = [
      { pageNum: 1, score: 0.9, snippet: "one" },
      { pageNum: 2, score: 0.8, snippet: "two" },
      { pageNum: 3, score: 0.7, snippet: "three" },
    ];
    const out = formatRagHits(hits, 2);
    expect(out).toContain("p.1");
    expect(out).toContain("p.2");
    expect(out).not.toContain("p.3");
  });

  it("formatIncuratorHits builds label from title/path", () => {
    const out = formatIncuratorHits([
      { title: "T", path: "02_Atoms/ATM-1.md", snippet: "s", score: 0.5 },
    ]);
    expect(out).toContain("T");
    expect(out).toContain("02_Atoms/ATM-1.md");
    expect(out).toContain("score=0.5");
  });

  it("formats an exact Markdown locator as a vault wikilink with its heading", () => {
    expect(
      formatVaultLocatorWikilink({
        source_kind: "vault_markdown",
        relpath: "02_Wiki/Optimization/Auto Calibration.md",
        heading: "Method",
        locator_status: "exact",
      })
    ).toBe("[[02_Wiki/Optimization/Auto Calibration#Method]]");
  });

  it("prefers an exact block id over a heading", () => {
    expect(
      formatVaultLocatorWikilink({
        source_kind: "promoted_wiki",
        relpath: "02_Wiki/Optimization/Auto Calibration.md",
        heading: "Method",
        block_id: "8f735d",
        locator_status: "exact",
      })
    ).toBe("[[02_Wiki/Optimization/Auto Calibration#^8f735d]]");
  });

  it("keeps a non-Markdown suffix and exact PDF page", () => {
    expect(
      formatVaultLocatorWikilink({
        source_kind: "vault_pdf",
        relpath: "04_Resources/Residual Learning.pdf",
        page_number: 7,
        locator_status: "exact",
      })
    ).toBe("[[04_Resources/Residual Learning.pdf#page=7]]");
  });

  it("falls back to a file root without retaining an unconfirmed anchor", () => {
    expect(
      formatVaultLocatorWikilink({
        source_kind: "vault_markdown",
        relpath: "03_Notes/Related Work.md",
        heading: "Missing heading",
        locator_status: "fallback_file",
      })
    ).toBe("[[03_Notes/Related Work]]");
  });

  it.each(["fallback_source", "duplicate_anchor", "stale", "unavailable"])(
    "does not expose a %s locator as a vault wikilink",
    (locatorStatus) => {
      expect(
        formatVaultLocatorWikilink({
          source_kind: "vault_markdown",
          relpath: "03_Notes/Related Work.md",
          locator_status: locatorStatus,
        })
      ).toBeNull();
    }
  );

  it("rejects external and unsafe paths instead of fabricating vault targets", () => {
    expect(
      formatVaultLocatorWikilink({
        source_kind: "vault_pdf",
        relpath: "04_Resources/reference-stub.md",
        external_uri: "/Users/example/Zotero/paper.pdf",
        locator_status: "exact",
      })
    ).toBeNull();
    expect(
      formatVaultLocatorWikilink({
        source_kind: "vault_markdown",
        relpath: "../outside.md",
        locator_status: "exact",
      })
    ).toBeNull();
    expect(
      formatVaultLocatorWikilink({
        source_kind: "vault_markdown",
        relpath: "/absolute.md",
        locator_status: "exact",
      })
    ).toBeNull();
    expect(
      formatVaultLocatorWikilink({
        source_kind: "vault_markdown",
        relpath: ".md",
        locator_status: "exact",
      })
    ).toBeNull();
    expect(
      formatVaultLocatorWikilink({
        source_kind: "vault_pdf",
        relpath: "04_Resources/reference-stub.md",
        locator_status: "exact",
      })
    ).toBeNull();
    expect(
      formatVaultLocatorWikilink({
        source_kind: "vault_markdown",
        relpath: "04_Resources/paper.pdf",
        locator_status: "exact",
      })
    ).toBeNull();
  });

  it("formatCuratorQueryResult preserves trace metadata without injecting backend answer", () => {
    const out = formatCuratorQueryResult(
      { ok: true, answer: "backend-only synthesis", route: "global", trace_id: "QTR-1" } as never,
      "q",
    );
    expect(out).toContain('<incurator_query_trace query="q"');
    expect(out).toContain('route="global"');
    expect(out).toContain('trace="QTR-1"');
    expect(out).not.toContain("backend-only synthesis");
    expect(out.trim().endsWith("</incurator_query_trace>")).toBe(true);
  });

  it("formatCuratorQueryResult exposes input/query metadata but not stale output language", () => {
    const out = formatCuratorQueryResult(
      {
        ok: true,
        question: "이 논문의 핵심이 뭐야?",
        answer: "핵심 답변",
        input_language: "Korean",
        english_query: "What is the core idea of this paper?",
        final_output_language: "Korean",
      } as never,
      "이 논문의 핵심이 뭐야?",
    );

    expect(out).toContain('input_language="Korean"');
    expect(out).toContain('english_query="What is the core idea of this paper?"');
    expect(out).not.toContain("final_output_language");
  });

  it("formatCuratorContextPack grounds provider context with evidence items", () => {
    const out = formatCuratorContextPack(
      {
        ok: true,
        operation: "context_fetch",
        contract_version: "1",
        pack_id: "PACK-1",
        trace_id: "QTR-1",
        retrieval_execution_id: "RTR-1",
        route: "local",
        snapshot: { snapshot_id: "SNAP-1" },
        budget: { used_tokens: 10, limit_tokens: 100 },
        items: [
          {
            kind: "source_span",
            record_id: "SPAN-1",
            summary: "Residual learning",
            detail: "Residual connections ease optimization.",
            expansion_handle: "EXP-1",
            verification_handle: "VER-1",
            locator: {
              source_kind: "vault_markdown",
              relpath: "02_Wiki/Residual Learning.md",
              heading: "Optimization",
              locator_status: "exact",
            },
          },
        ],
        evidence: [],
        source_span_ids: ["SPAN-1"],
        warnings: [],
        next: [],
      },
      "What does residual learning do?",
    );

    expect(out).toContain('<incurator_evidence_pack query="What does residual learning do?"');
    expect(out).toContain('pack="PACK-1"');
    expect(out).toContain('snapshot="SNAP-1"');
    expect(out).toContain("Residual connections ease optimization.");
    expect(out).toContain("EXP-1");
    expect(out).toContain("VER-1");
    expect(out).toContain("vault_link_target: [[02_Wiki/Residual Learning#Optimization]]");
    expect(out).not.toContain("<incurator_answer");
    expect(out).not.toContain("support=");
    expect(out).not.toContain("formula=");
    expect(out).not.toContain("omitted_pack_items");
  });

  describe("Zotero PDF attribution", () => {
    const locator = {
      source_kind: "vault_pdf", source_id: 17, locator_status: "exact", page_number: 8,
      relpath: '04_Resources/Private/기하 & "Motion"-2.md',
      external_uri: "zotero://open-pdf/library/items/ABCD2345",
    };
    const item = {
      kind: "search_hit", record_id: "SPAN-ab12cd34", source_span_ids: ["SPAN-ab12cd34"],
      truth_state: "source_supported", freshness_state: "ok", summary: "Method", detail: "Original passage.", locator,
    };

    it.each(["search_hit", "source_span"])("keeps the escaped label and page with the %s body", kind => {
      const original = {...item, kind, locator: Object.freeze({...locator})};
      const pack = prepareCuratorContextPack({ok: true, items: [original]}, "Compare");
      expect(pack.text).toContain('pdf_excerpt: reference_label="기하 &amp; &quot;Motion&quot;-2" indexed_page_number=8');
      expect(pack.text).toContain("Original passage.");
      expect(pack.text).not.toMatch(/vault_link_target|\[\[|04_Resources|Private|\.md|zotero:|ABCD2345/);
      expect(original.locator).toEqual(locator);
      const short = pack.fit(pack.text.length - 1);
      expect(short).toContain("partial (0/1)");
      expect(short).not.toMatch(/pdf_excerpt|Original passage/);
    });

    it("never attributes a derived, stale, empty or ambiguous passage to the PDF", () => {
      for (const change of [
        {kind: "community_report"}, {truth_state: "derived"}, {truth_state: undefined},
        {freshness_state: "stale"}, {detail: " "}, {source_span_ids: ["SPAN-12345678"]},
        {source_span_ids: [...item.source_span_ids, "SPAN-12345678"]},
        {record_id: "KNU-ab12cd34", source_span_ids: ["KNU-ab12cd34"]},
      ]) {
        const out = formatCuratorContextPack({ok: true, items: [{...item, ...change}]}, "q");
        expect(out).not.toMatch(/pdf_excerpt|reference_label|ABCD2345|Motion/);
      }
    });

    it("rejects unknown targets, unsafe labels and unverified pages", () => {
      for (const change of [
        {source_kind: "external_uri"}, {locator_status: "fallback_file"}, {locator_status: "stale"},
        {source_id: 0}, {page_number: 0}, {page_number: 2.5}, {page_number: "3"},
        {external_uri: "/private/paper.pdf"}, {external_uri: locator.external_uri + "?page=7"},
        {external_uri: "zotero://open-pdf/library/items/other"},
        ...["../Private.md", "04_Resources/../Private.md", "04_Resources/Paper.pdf",
          "Notes/Paper.md", "04_Resources/[[Link]].md", "04_Resources/Paper\nHeading.md",
          "04_Resources/Paper\u2028Heading.md", "04_Resources/<tag>.md", "04_Resources/file:Private.md",
          "04_Resources/ABCD2345.md"].map(relpath => ({relpath})),
      ]) {
        const out = formatCuratorContextPack({ok: true, items: [{...item, locator: {...locator, ...change}}]}, "q");
        expect(out).not.toMatch(/pdf_excerpt|vault_link_target|ABCD2345|Private|Motion/);
      }
    });
  });

  it("keeps fixed deep retrieval warnings after clipping and excludes private diagnostics", () => {
    const primary = "no primary source passage in selected evidence";
    const local = "Discovery: exploration unavailable, using local retrieval";
    const pack = prepareCuratorContextPack({
      ok: true,
      warnings: [primary, local, local + " /private/log", "vector_failed: /private/path"],
      items: [{kind: "search_hit", record_id: "SPAN-A", detail: "a".repeat(1200)}],
    }, "compare");
    const excerpt = pack.fit(500);
    expect(pack.status).toContain("Vector search failed");
    expect(excerpt).toContain("partial (0/1)");
    expect(excerpt).toContain(primary);
    expect(excerpt).toContain(local);
    expect(pack.status + pack.text + excerpt).not.toContain("/private/");
  });

  it("distinguishes claim and formula checks even when both claims link to a note", () => {
    const out = formatCuratorContextPack({
      ok: true,
      items: ["verified", "unchecked"].map((support, i) => ({
        kind: "search_hit", record_id: "KNU-" + i,
        truth_state: "source_supported", freshness_state: "ok",
        support_state: support, formula_state: i ? "uncertain" : "preserved_in_text",
        source_span_ids: Array.from({ length: 10 }, (_, j) => "SPAN-" + j),
        detail: "$L(x)=I(x)/\\pi$",
      })),
    }, "방사휘도 수식?");
    expect(out).toContain("support=verified formula=preserved_in_text");
    expect(out).toContain("support=unchecked formula=uncertain");
    expect(out).toContain("SPAN-7 (+2 more)");
    expect(out).toContain("$L(x)=I(x)/\\pi$");
  });

  it("preserves an ellipsis line inside a cited equation crossing the detail limit", () => {
    const equation = "$x_1+\n…\n+x_n=" + "a+b+".repeat(110) + "1$";
    const detail = "k".repeat(1200) + "\n…\n" + equation;
    const item = {kind: "search_hit", record_id: "SPAN-1", source_span_ids: ["SPAN-1"], detail};
    expect(formatCuratorContextPack({ok: true, items: [item]}, "q")).toContain(detail);
  });

  it("keeps the ordinary cap outside bounded, complete supplements from a single L1 record", () => {
    const equation = "$$y=" + "x".repeat(500) + "$$";
    const detail = "k".repeat(1200) + "\n…\n" + equation;
    const span = {kind: "search_hit", record_id: "SPAN-1", source_span_ids: ["SPAN-1"], detail};
    for (const change of [
      {kind: "entity"}, {source_span_ids: ["SPAN-2"]}, {source_span_ids: ["SPAN-1", "SPAN-2"]},
      {record_id: "", source_span_ids: [""]}, {record_id: "KNU-1", source_span_ids: ["KNU-1"]},
      {detail: "k" + detail}, {detail: detail.slice(0, -1)}, {detail: detail + "more"},
      {detail: detail.replace("…", "...")}, {detail: detail.replace("$$y", "y")},
      {detail: detail.replace("y", "y".repeat(400))}, {detail: detail.replace("y", () => "y$$ and $$y")},
    ]) {
      const item = {...span, ...change};
      const out = formatCuratorContextPack({ok: true, items: [item]}, "q");
      expect(out).toContain(item.detail.slice(0, 1600) + "\n[...truncated]");
    }
  });

  it("reports the display limit separately from backend expansion", () => {
    const out = formatCuratorContextPack({
      ok: true,
      items: Array.from({ length: 14 }, (_, i) => ({
        kind: "source_span", record_id: "SPAN-" + i,
      })),
      next: [{ expansion_handle: "EXP-1" }],
    }, "q");
    expect(out).toContain("SPAN-11");
    expect(out).not.toContain("SPAN-12");
    expect(out).toContain("omitted_pack_items: 2");
    expect(out).toContain("omitted_expansion_handles: 1");
  });
});

it("marks the model's own shortened evidence as partial even after a sufficient fetch", () => {
  const pack = {ok: true, coverage: {sufficiency: "sufficient"},
    items: Array.from({length: 13}, (_, i) => ({kind: "span", record_id: String(i), detail: "m".repeat(120)}))};
  const prepared = prepareCuratorContextPack(pack, "why?");
  expect(prepared.text).toContain("prompt_coverage: partial (12/13)");
  const small = prepared.fit(540);
  const visible = small.match(/^id: span/gm)?.length;
  expect(visible).toBeGreaterThan(0);
  expect(small).toContain(`prompt_coverage: partial (${visible}/13)`);
});
