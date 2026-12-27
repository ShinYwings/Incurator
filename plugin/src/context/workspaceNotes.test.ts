import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildRetrievalQuery } from "./questionContext";
import {
  buildWorkspaceNotesBlock,
  forgetWorkspaceIndex,
  isConsultableNote,
  notesInWorkspace,
  searchWorkspaceNotes,
  workspaceSignature,
  type WorkspaceVaultPort,
} from "./workspaceNotes";

/**
 * v0.57.0 P5b — the reader's own project notes, consulted but never ingested.
 *
 * Measured on the reporting vault: 137 markdown files, 36 ingested, and 75 of
 * the gap are research notes inside one workspace. Duty 2 ("remind me what I
 * already wrote") could not be true while those were invisible — and the user's
 * decision was that they must stay out of the knowledge graph, so this is a
 * retrieval path rather than an ingestion one.
 */

const WS = "01_Workspaces/COLMAP free GS";

function vaultWith(files: Record<string, string>, mtime = 1): WorkspaceVaultPort {
  return {
    list: () => Object.keys(files).map((path) => ({ path, mtime })),
    read: vi.fn(async (path: string) => files[path] ?? ""),
  };
}

beforeEach(() => forgetWorkspaceIndex(WS));

describe("isConsultableNote", () => {
  it("takes the reader's notes", () => {
    expect(isConsultableNote(`${WS}/Research Notes/svd.md`)).toBe(true);
    expect(isConsultableNote(`${WS}/01_Theory/rotations.md`)).toBe(true);
  });

  it("refuses the agent's own scaffolding", () => {
    // Quoting the agent's plans and relay state back to the reader as "notes
    // you wrote" is worse than surfacing nothing. 13 of the workspace's 88
    // markdown files are under .agents/.
    expect(isConsultableNote(`${WS}/.agents/RELAY.md`)).toBe(false);
    expect(isConsultableNote(`${WS}/.agents/plans/01_thing.md`)).toBe(false);
    expect(isConsultableNote(`${WS}/CLAUDE.md`)).toBe(false);
    expect(isConsultableNote(`${WS}/AGENTS.md`)).toBe(false);
  });

  it("refuses non-markdown and machine directories", () => {
    expect(isConsultableNote(`${WS}/curate.yml`)).toBe(false);
    expect(isConsultableNote(`${WS}/.obsidian/workspace.json`)).toBe(false);
    expect(isConsultableNote(`${WS}/.curator/state.sqlite`)).toBe(false);
  });
});

describe("notesInWorkspace", () => {
  const entries = [
    { path: `${WS}/Research Notes/a.md`, mtime: 1 },
    { path: `${WS}/.agents/RELAY.md`, mtime: 1 },
    { path: "01_Workspaces/Other Project/b.md", mtime: 1 },
    { path: "03_Notes/c.md", mtime: 1 },
  ];

  it("takes only this workspace, machinery excluded", () => {
    expect(notesInWorkspace(entries, WS).map((e) => e.path)).toEqual([
      `${WS}/Research Notes/a.md`,
    ]);
  });

  it("does not leak a sibling project's notes", () => {
    // Scoping is the point: another project's working notes are as irrelevant
    // as another user's.
    expect(notesInWorkspace(entries, WS).some((e) => e.path.includes("Other Project"))).toBe(
      false,
    );
  });

  it("returns nothing when there is no active workspace", () => {
    expect(notesInWorkspace(entries, "")).toEqual([]);
  });

  it("an empty workspace does not degenerate into matching everything", () => {
    // Without the explicit guard the prefix becomes "/", which matches nothing
    // for vault-relative paths but DOES match an absolute one. That difference
    // is the whole reason the guard is there, so pin it rather than leave a
    // defensive line no test covers.
    const withAbsolute = [
      { path: "/etc/passwd.md", mtime: 1 },
      { path: `${WS}/Research Notes/a.md`, mtime: 1 },
    ];
    expect(notesInWorkspace(withAbsolute, "")).toEqual([]);
  });
});

describe("workspaceSignature", () => {
  it("changes when a file is edited, added, or removed", () => {
    const base = [{ path: "a.md", mtime: 1 }, { path: "b.md", mtime: 1 }];
    const edited = [{ path: "a.md", mtime: 2 }, { path: "b.md", mtime: 1 }];
    const added = [...base, { path: "c.md", mtime: 1 }];
    const removed = [{ path: "a.md", mtime: 1 }];

    expect(workspaceSignature(base)).not.toEqual(workspaceSignature(edited));
    expect(workspaceSignature(base)).not.toEqual(workspaceSignature(added));
    expect(workspaceSignature(base)).not.toEqual(workspaceSignature(removed));
  });

  it("is stable under listing order", () => {
    const a = [{ path: "a.md", mtime: 1 }, { path: "b.md", mtime: 2 }];
    const b = [{ path: "b.md", mtime: 2 }, { path: "a.md", mtime: 1 }];
    expect(workspaceSignature(a)).toEqual(workspaceSignature(b));
  });
});

describe("searchWorkspaceNotes", () => {
  const named = WS + "/00_Project/methodology.md";
  const mentions = Object.fromEntries(
    Array.from({ length: 6 }, (_, i) => [WS + "/mention" + i + ".md", "See methodology.md for details."])
  );

  it.each(["methodology.md", "00_Project/methodology.md", named, "methodology.md에서 논의한 결과는?"])(
    "puts the reader's exact reference ahead of stronger mentions: %s", async query => {
      const vault = vaultWith({ [named]: "Our actual protocol.", ...mentions });
      const hits = await searchWorkspaceNotes(vault, WS, query);
      expect(hits).toHaveLength(4);
      expect(hits[0]).toMatchObject({ path: named, snippet: "Our actual protocol." });
      expect(new Set(hits.map(hit => hit.path)).size).toBe(4);
      expect(await searchWorkspaceNotes(vault, WS, query, 1)).toEqual(hits.slice(0, 1));
      expect(vault.read).toHaveBeenCalledTimes(7);
    });

  it("keeps name order, original Unicode spelling, and the relevant body window", async () => {
    const korean = (WS + "/실험 기록/최종 결정.md").normalize("NFD");
    const vault = vaultWith({
      [named]: "Protocol.",
      [korean]: "draft ".repeat(1800) + "\n## 잔차함수\n고유한 결론",
    });
    const hits = await searchWorkspaceNotes(
      vault, WS, "실험 기록/최종 결정.md와 methodology.md, methodology.md에서 잔차함수는?"
    );
    expect(hits.map(h => h.path)).toEqual([korean, named]);
    expect(hits[0].snippet).toContain("고유한 결론");
    expect(hits[0].snippet.length).toBeLessThanOrEqual(1200);
    expect(buildWorkspaceNotesBlock(hits)).not.toContain("최종 결정.md");
  });

  it("does not guess an ambiguous basename even when only one duplicate is readable", async () => {
    const duplicate = WS + "/other/methodology.md";
    const vault = vaultWith({ [named]: "Protocol.", [duplicate]: "" });
    expect(await searchWorkspaceNotes(vault, WS, "methodology.md")).toEqual([]);
    expect((await searchWorkspaceNotes(vault, WS, "00_Project/methodology.md"))[0].path).toBe(named);
    expect(await searchWorkspaceNotes(vault, WS, "other/methodology.md")).toEqual([]);
    expect((await searchWorkspaceNotes(vaultWith({ [named]: "Protocol." }), WS, "methodology.md"))[0].path)
      .toBe(named);
  });

  it.each([
    "foreign/methodology.md", "foreign/extra methodology.md", "foreign/old 00_Project/methodology.md",
    "01_Workspaces/Other Project/2026 (old) methodology.md", "foreign/user's methodology.md",
    'foreign/"methodology.md"', '"foreign/old methodology.md"',
    "not-methodology.md", "methodology.md.bak", "methodology.md/sub", "methodology.md5",
    "[[methodology.md]]", "![[methodology.md|methodology.md]]", "[methodology.md](target)",
    "![image](methodology.md)", "https://example.com/?file=methodology.md", "AGENTS.md",
  ])("does not assign a filename slot for %s", async query => {
    const vault = vaultWith({ [named]: "Protocol.", [WS + "/AGENTS.md"]: "Rules." });
    expect(await searchWorkspaceNotes(vault, WS, query)).toEqual([]);
  });

  it("preserves matched lines even in named notes with a normalized body hit", async () => {
    const vault = vaultWith({ [named]: "draft ".repeat(2500) + "\n## Plücker\nPROOF", ...mentions });
    const hits = await searchWorkspaceNotes(vault, WS, "methodology.md Plucker", 1);
    expect(hits[0].path).toBe(named);
    expect(hits[0].snippet).toContain("PROOF");
  });

  it.each(["", "[[First|장문 레퍼런스]] ", "https://example.com/note.md "])(
    "preserves the requested term when a path competes for the snippet after %s", async prefix => {
      const path = "manual_longfolder/handbook_details.md";
      const gap = "\n" + "draft ".repeat(500) + "\n";
      const text = "manual handbook" + gap + "## longfolder AX420" + gap + "AX42 FOUND";
      const vault = vaultWith({ [WS + "/" + path]: text, ...mentions });
      const ask = prefix + path + "에서 AX42는 어디에?";
      const hits = await searchWorkspaceNotes(vault, WS, ask);
      expect(hits[0].path).toBe(WS + "/" + path);
      expect(hits[0].snippet).toContain("AX42 FOUND");
    }
  );

  it("keeps the selected topic for a filename-only question", async () => {
    const text = "00 Project methodology md\n" + "draft ".repeat(800) + "\nPlücker FOUND";
    const vault = vaultWith({ [named]: text });
    const ask = "00_Project/methodology.md";
    const hits = await searchWorkspaceNotes(vault, WS, buildRetrievalQuery("Plucker", ask), 4, ask);
    expect(hits[0].snippet).toContain("Plücker FOUND");
  });

  it.each(["Plucker.md?", '"Plucker.md"', "Plucker.md 설명해줘", "Plucker.md에서?"])(
    "retains a clipped filename hit when the remaining terms do not match %s", async ask => {
      const text = "front matter\n" + "draft ".repeat(800) + "\nPlücker FOUND " + "tail ".repeat(130);
      const hits = await searchWorkspaceNotes(vaultWith({ [WS + "/Plucker.md"]: text }), WS, ask);
      expect(hits[0].snippet).toContain("Plücker FOUND");
    }
  );

  it.each([["Plucker", "Plücker"], ["회전행렬", "회전행렬".normalize("NFD")]])(
    "prioritizes the actual subject %s over a multiword selection", async (term, spelling) => {
      const text = "camera rotation\n" + "draft ".repeat(500) + "\nmanual handbook " + spelling + " FOUND";
      const ask = "manual_handbook.md " + term;
      const vault = vaultWith({ [WS + "/manual_handbook.md"]: text });
      const hits = await searchWorkspaceNotes(vault, WS, buildRetrievalQuery("camera rotation", ask), 4, ask);
      expect(hits[0].snippet).toContain("FOUND");
    }
  );

  it("keeps the final question before a long introduction in named-note windows", async () => {
    const text = "related concepts\n" + "draft ".repeat(500) + "\nAX42 FOUND";
    const ask = "manual.md related concepts " + "one two three four five six seven eight nine ten " +
      "alpha beta gamma delta epsilon zeta.\n\nAX42는 어디에?";
    const hits = await searchWorkspaceNotes(vaultWith({ [WS + "/manual.md"]: text }), WS, ask);
    expect(hits[0].snippet).toContain("AX42 FOUND");
  });

  it("recognizes adjacent names in a comma-separated list", async () => {
    const other = WS + "/other.md";
    const vault = vaultWith({ [named]: "Protocol.", [other]: "Draft." });
    const hits = await searchWorkspaceNotes(vault, WS, "methodology.md,other.md");
    expect(hits.map(hit => hit.path)).toEqual([named, other]);
  });

  it.each(['Compare A/B in "final.md"?', "What is 1/2? See final.md"])(
    "keeps a separate exact filename after a slash in prose: %s", async query => {
      const path = WS + "/final.md";
      const hits = await searchWorkspaceNotes(vaultWith({ [path]: "Protocol." }), WS, query);
      expect(hits.map(hit => hit.path)).toEqual([path]);
    }
  );

  it.each(["plan.md final.md", 'See "plan.md final.md" please'])(
    "gives the whole filename priority over its parts: %s", async query => {
      const path = WS + "/plan.md final.md";
      const vault = vaultWith({ [path]: "Protocol.", [WS + "/plan.md"]: "Older.", [WS + "/final.md"]: "Draft." });
      expect((await searchWorkspaceNotes(vault, WS, query)).map(hit => hit.path)).toEqual([path]);
    }
  );

  it("keeps filenames from a selected passage out of the reader's named references", async () => {
    const vault = vaultWith({ [named]: "Protocol.", [WS + "/result.md"]: "Stored finding." });
    const question = "result.md\n\n설명해줘";
    const hits = await searchWorkspaceNotes(
      vault, WS, buildRetrievalQuery("methodology.md", question), 4, question,
    );
    expect(hits.map(h => h.path)).toEqual([WS + "/result.md"]);
  });

  it("keeps the original BM25 order after a named note with an overlapping body hit", async () => {
    const vault = vaultWith({ [named]: "Details.", ...mentions });
    const order = await searchWorkspaceNotes(vault, WS, "details", 7);
    const hits = await searchWorkspaceNotes(vault, WS, "methodology.md details", 4);
    expect(hits.map(h => h.path)).toEqual([named, ...order.filter(h => h.path !== named).slice(0, 3).map(h => h.path)]);
  });

  const files = {
    [`${WS}/Research Notes/degeneracy.md`]:
      "Degenerate configurations appear when the baseline collapses. " +
      "I concluded the line-based initialisation avoids this.",
    [`${WS}/01_Theory/rotations.md`]:
      "Rotation averaging notes. Quaternion parameterisation and its pitfalls.",
    [`${WS}/.agents/RELAY.md`]: "Degenerate baseline agent bookkeeping goes here.",
  };

  it("finds the reader's note by its content", async () => {
    const hits = await searchWorkspaceNotes(vaultWith(files), WS, "degenerate baseline");
    expect(hits.length).toBeGreaterThan(0);
    expect(hits[0].path).toBe(`${WS}/Research Notes/degeneracy.md`);
    expect(hits[0].snippet).toMatch(/baseline/i);
  });

  it("matches a Korean topic with a particle and includes the answer under the heading", async () => {
    const vault = vaultWith({
      [`${WS}/lighting.md`]: "draft ".repeat(2500) + "\n## 방사휘도\nunique proof",
    });
    const hits = await searchWorkspaceNotes(vault, WS, "방사휘도는 어떻게 계산해?");
    expect(buildWorkspaceNotesBlock(hits)).toContain("## 방사휘도\nunique proof");
    expect(hits[0].snippet.length).toBeLessThanOrEqual(1200);
    expect(vault.read).toHaveBeenCalledTimes(1);
  });

  it("keeps exact Korean terms too and locates a distant answer on one long line", async () => {
    const vault = vaultWith({
      [`${WS}/model.md`]: "draft ".repeat(2500) + "데이터베이스가 unique proof " + "more ".repeat(2500),
    });
    const hits = await searchWorkspaceNotes(vault, WS, "데이터베이스가");
    expect(buildWorkspaceNotesBlock(hits)).toContain("데이터베이스가 unique proof");
    expect(hits[0].snippet.length).toBeLessThanOrEqual(1200);
    expect(vault.read).toHaveBeenCalledTimes(1);
  });

  it.each(["search", "research", "discovery"] as const)(
    "never replaces the sole normalized match with nearby stopwords in %s", async mode => {
      const text = "This is the introduction of an unrelated note.\n" + "draft ".repeat(900)
        + "\nPlücker FOUND\n" + "tail ".repeat(800);
      const q = "What is the meaning of Plucker?";
      const [hit] = await searchWorkspaceNotes(vaultWith({ [WS + "/log.md"]: text }), WS, q, 4, q, mode);
      expect(hit.snippet).toContain("Plücker FOUND");
    }
  );

  it.each(["search", "research", "discovery"] as const)(
    "counts an accented term across rows and retains its original spelling in %s", async mode => {
      const result = "Vector\nshape\nPlücker FOUND".normalize("NFD");
      const text = "Vector shape\n" + "draft ".repeat(900) + "\n" + result + "\n" + "tail ".repeat(800);
      const q = "Vector shape Plucker";
      const [hit] = await searchWorkspaceNotes(vaultWith({ [WS + "/log.md"]: text }), WS, q, 4, q, mode);
      expect(hit.snippet).toContain(result);
    }
  );

  it.each(["search", "research", "discovery"] as const)(
    "keeps co-occurring measurements across nearby lines in %s", async mode => {
      const table = "| Device | Room | Time |\n|---|---|---|\n| AX50 | Loft | 23 ms |\n| ZB20 | Loft | 14 ms |";
      const vault = vaultWith({
        [WS + "/log.md"]: "Synchronization\n" + "메모\n".repeat(160) + "Benchmark 실험 기록 측정\n"
          + "메모\n".repeat(900) + table + "\nend ".repeat(900),
      });
      const q = "Synchronization Benchmark 실험 기록 Room Loft에서 Device AX50과 ZB20 측정 시간 비교";
      const [hit] = await searchWorkspaceNotes(vault, WS, q, 4, q, mode);
      expect(hit.snippet).toContain(table);
      expect(hit.snippet.length).toBeLessThanOrEqual(1200);
    }
  );

  it("finds a measured result even when the subject is on the preceding line", async () => {
    const result = "## LM 관측값\n\n수락: 18회. CG가 25회 모두 실행됐다.";
    const vault = vaultWith({
      [WS + "/log.md"]: "Synchronization\n" + "메모\n".repeat(160) + "Benchmark 검증 기록 3월 15일\n"
        + "초안 ".repeat(900) + "\n" + result + "\nend ".repeat(900)
        + "\n인용할 선행 연구 목록\n출처 표기 방법과 데이터",
    });
    const q = "Synchronization Benchmark 검증 기록 3월 15일 LM 수락 횟수와 CG가 25회 모두 실행된 이유?"
      + "\n인용할 선행 연구 목록, 출처 표기 방법과 데이터.";
    const [hit] = await searchWorkspaceNotes(vault, WS, q, 4, q, "search");
    expect(hit.snippet).toContain(result);
  });

  it("reports the original one-based lines even for CRLF, blank lines and a terminal newline", async () => {
    const text = "## Scope\r\n\r\n🌱 Delta\r\n";
    const hits = await searchWorkspaceNotes(vaultWith({ [WS + "/short.md"]: text }), WS, "Delta");
    expect(buildWorkspaceNotesBlock(hits)).toContain('lines="1-3">\n' + text);
  });

  it("reports each separated source range without counting omission markers as lines", async () => {
    const text = "Beacon\n" + "123456789\n".repeat(300) + "RemoteIdentifier";
    const hits = await searchWorkspaceNotes(vaultWith({ [WS + "/split.md"]: text }), WS, "Beacon RemoteIdentifier");
    expect(hits[0].snippet).toContain("[... omitted ...]");
    const [first, second] = hits[0].snippet.split("\n[... omitted ...]\n");
    const end = first.trimEnd().split("\n").length;
    const start = 303 - second.split("\n").length;
    expect(buildWorkspaceNotesBlock(hits)).toContain(`lines="1-${end},${start}-302"`);
  });

  it.each(["search", "research", "discovery"] as const)(
    "preserves measurements next to a strong match before distant output instructions in %s", async mode => {
      const text = "CitationTemplate author link title year format source\n" + "draft ".repeat(800)
        + "\n## Run\n\nComparison: 18.52 → 12.91 ms\n" + "method ".repeat(52)
        + "\nDelta Alpha\nOmega Benchmark\n" + "more ".repeat(700);
      const q = "Compare Delta Alpha Omega Benchmark.\nCitationTemplate author link title year format source.";
      const [hit] = await searchWorkspaceNotes(vaultWith({ [WS + "/log.md"]: text }), WS, q, 4, q, mode);
      expect(hit.snippet).toContain("Comparison: 18.52 → 12.91 ms");
      expect(hit.snippet).toContain("Delta Alpha\nOmega Benchmark");
      expect(hit.snippet.length).toBeLessThanOrEqual(1200);
      expect(buildWorkspaceNotesBlock([hit])).toContain('lines="2-9"');
    }
  );

  it.each(["Merge", "2DGS", "View42", "Scan8D"])("keeps a second requested term near %s in prose", async method => {
    const text = "Initial recovery disabled.\n" + "notes ".repeat(400)
      + `\n${method} alpha\nBeta gamma.\n` + "draft ".repeat(400);
    const q = `Compare recovery with ${method} alpha beta gamma. Cite the exact source.`;
    const [hit] = await searchWorkspaceNotes(vaultWith({ [WS + "/log.md"]: text }), WS, q, 4, q, "research");
    expect(hit.snippet).toContain("Initial recovery disabled.");
    expect(hit.snippet).toContain(`${method} alpha\nBeta gamma.`);
  });

  it("keeps the current question searchable after a long selection", async () => {
    const selected = Array.from({ length: 20 }, (_, i) => "token" + i).join(" ");
    const vault = vaultWith({ [WS + "/loss.md"]: "draft ".repeat(2500) + "손실함수 unique proof" });
    const query = buildRetrievalQuery(selected, "그럼 손실함수는?");
    const hits = await searchWorkspaceNotes(vault, WS, query);
    expect(buildWorkspaceNotesBlock(hits)).toContain("손실함수 unique proof");
  });

  it("keeps a normalized BM25 hit when the literal query has different accents", async () => {
    const vault = vaultWith({ [WS + "/line.md"]: "draft ".repeat(2500) + "\n## Plücker\nunique proof" });
    const hits = await searchWorkspaceNotes(vault, WS, "Plucker");
    expect(buildWorkspaceNotesBlock(hits)).toContain("## Plücker\nunique proof");
  });

  it.each([
    ["Plucker", "Plücker KNOWN_ANSWER " + "words ".repeat(120)],
    ["Plucker", "words ".repeat(1400) + "Plücker KNOWN_ANSWER"],
    ["What is Plucker?", "What " + "words ".repeat(1400) + "Plücker KNOWN_ANSWER"],
  ])("finds the original accented term even when the matching line was clipped %#", async (query, line) => {
    const vault = vaultWith({ [WS + "/line.md"]: "draft ".repeat(1200) + "\n" + line });
    const hits = await searchWorkspaceNotes(vault, WS, query);
    expect(buildWorkspaceNotesBlock(hits)).toContain("Plücker KNOWN_ANSWER");
    expect(hits[0].snippet.length).toBeLessThanOrEqual(1200);
    expect(vault.read).toHaveBeenCalledTimes(1);
  });

  it.each(["...", " words".repeat(120), " words".repeat(1400) + "..."])(
    "keeps the winning line when an earlier heading repeats a normalized term %#", async suffix => {
      const text = "## Plücker\n\n" + "draft ".repeat(1200) + "\r\nPlücker Schön KNOWN_ANSWER" + suffix;
      const hits = await searchWorkspaceNotes(vaultWith({ [WS + "/line.md"]: text }), WS, "Plucker Schon");
      expect(buildWorkspaceNotesBlock(hits)).toContain("Plücker Schön KNOWN_ANSWER");
      expect(hits[0].snippet.length).toBeLessThanOrEqual(1200);
    });

  it("never returns agent scaffolding, even when it matches best", async () => {
    const hits = await searchWorkspaceNotes(vaultWith(files), WS, "agent bookkeeping");
    expect(hits.every((h) => !h.path.includes(".agents/"))).toBe(true);
  });

  it("consults nothing outside a workspace rather than falling back to the vault", async () => {
    // A vault-wide fallback would reintroduce the ephemeral whole-vault index
    // §4.7 rejected on measured grounds.
    expect(await searchWorkspaceNotes(vaultWith(files), "", "degenerate")).toEqual([]);
  });

  it("reads each note once per change, not once per question", async () => {
    // §4.7's whole objection to the rejected design was rebuild-per-call, which
    // measured 331x the bulk path elsewhere.
    const vault = vaultWith(files);
    await searchWorkspaceNotes(vault, WS, "degenerate");
    const afterFirst = (vault.read as ReturnType<typeof vi.fn>).mock.calls.length;
    expect(afterFirst).toBeGreaterThan(0);

    await searchWorkspaceNotes(vault, WS, "rotation averaging");
    expect((vault.read as ReturnType<typeof vi.fn>).mock.calls.length).toBe(afterFirst);
  });

  it("re-reads after the reader edits a note", async () => {
    const vault = vaultWith(files, 1);
    await searchWorkspaceNotes(vault, WS, "degenerate");
    const afterFirst = (vault.read as ReturnType<typeof vi.fn>).mock.calls.length;

    const touched = vaultWith(files, 2);
    (touched.read as ReturnType<typeof vi.fn>).mockImplementation(vault.read);
    await searchWorkspaceNotes(touched, WS, "degenerate");
    expect((vault.read as ReturnType<typeof vi.fn>).mock.calls.length).toBeGreaterThan(
      afterFirst,
    );
  });

  it("survives a note that cannot be read", async () => {
    const vault: WorkspaceVaultPort = {
      list: () => [{ path: `${WS}/broken.md`, mtime: 1 }, { path: `${WS}/ok.md`, mtime: 1 }],
      read: async (path) => {
        if (path.endsWith("broken.md")) throw new Error("EACCES");
        return "readable content about baselines";
      },
    };
    const hits = await searchWorkspaceNotes(vault, WS, "baselines");
    expect(hits.map((h) => h.path)).toEqual([`${WS}/ok.md`]);
  });
});

describe("deep project comparisons", () => {
  const dated = (day: number) => WS + "/logs/2026-05-" + String(day).padStart(2, "0") + "_run.md";
  const protocol = WS + "/methods.md";
  const files = {
    ...Object.fromEntries(Array.from({ length: 8 }, (_, i) => [dated(i + 1), "기하학 비교"])),
    [protocol]: "기하학 비교",
    [dated(9)]: "기하학 " + "unrelated ".repeat(500),
    ["01_Workspaces/Other/2026-05-10.md"]: "기하학 비교",
  };

  it.each(["research", "discovery"] as const)("preserves the leader, recent relevant evidence and a reference in %s", async mode => {
    const vault = vaultWith(files);
    const q = "기하학을 비교";
    const ordinary = await searchWorkspaceNotes(vault, WS, q, 4, q, "search");
    expect(ordinary.map(h => h.path)).toEqual([1, 2, 3, 4].map(dated));
    const deep = await searchWorkspaceNotes(vault, WS, q, 4, q, mode);
    expect(deep.map(h => h.path)).toEqual([dated(1), dated(8), protocol, dated(2)]);
    expect(vault.read).toHaveBeenCalledTimes(10);
    expect(await searchWorkspaceNotes(vault, "", q, 4, q, mode)).toEqual([]);
  });

  it.each(["5월 6일", "2026-05-06", "2026년 5월 6일"])("prioritizes a requested %s after named notes", async date => {
    const vault = vaultWith({ ...files, [WS + "/named.md"]: "unrelated" });
    const q = `named.md ${date} 기하학 비교`;
    const hits = await searchWorkspaceNotes(vault, WS, q, 3, q, "research");
    expect(hits.map(h => h.path)).toEqual([WS + "/named.md", dated(6), dated(1)]);
  });

  it.each(["최근", "최근에", "최근의", "최신의", "latest"])("looks beyond sixteen comparable hits only when explicitly asked for %s", async when => {
    const vault = vaultWith({
      ...Object.fromEntries(Array.from({ length: 20 }, (_, i) => [dated(i + 1), "optical geometry"])),
      [dated(21)]: "geometry " + "noise ".repeat(500),
    });
    const q = when + " optical geometry";
    const first = async (query: string, mode: "search" | "research") =>
      (await searchWorkspaceNotes(vault, WS, query, 2, query, mode)).map(h => h.path);
    expect(await first(q, "research")).toEqual([dated(1), dated(20)]);
    expect(await first(q, "search")).toEqual([dated(1), dated(2)]);
    expect(await first("optical geometry", "research")).toEqual([dated(1), dated(16)]);
  });

  it("does not treat a date from a prior turn as an explicit date or invent an unmatched record", async () => {
    const vault = vaultWith(files);
    const q = "기하학 비교";
    const hits = await searchWorkspaceNotes(vault, WS, "5월 6일\n\n" + q, 2, q, "discovery");
    expect(hits.map(h => h.path)).toEqual([dated(1), dated(8)]);
    expect(await searchWorkspaceNotes(vault, WS, "5월 6일", 4, "5월 6일", "research")).toEqual([]);
  });

  it("matches particles attached to source terms while quoting the original Korean line", async () => {
    const text = "첫 실험 장비 거리\n오차\n" + "filler ".repeat(2200) + "\n첫 실험 장비의 거리 오차는 42 mm";
    const q = "첫 실험 장비 거리 오차";
    const hits = await searchWorkspaceNotes(vaultWith({ [dated(5)]: text }), WS, q, 4, q, "discovery");
    expect(hits[0].snippet).toContain("장비의 거리 오차는 42 mm");
  });
});

describe("project methods alongside the original paper", () => {
  const experiment = WS + "/2026-04-05.md";
  const method = WS + "/method.md";
  const question = "Sensor drift 실험에서 온도와 보정 오차를 대조해 줘.";
  const header = "Sensor drift 실험 온도 보정 오차";
  const passage = "보정 오차는 phase delay 때문에 증가했다. Sensor drift: spectral leakage accumulates.";
  const methodText = [header, "noise ".repeat(300), passage, "other ".repeat(300)].join("\r\n");
  const port = () => vaultWith({[experiment]: header, [method]: methodText});
  const original = {
    kind: "source_span", record_id: "SPAN-a1234567", source_span_ids: ["SPAN-a1234567"],
    truth_state: "source_supported", freshness_state: "ok",
    locator: {source_id: 7, source_kind: "vault_pdf", locator_status: "exact", page_number: 3},
    detail: "A phase delay causes spectral leakage. Bias accumulates. PAPER_ONLY",
  };

  it.each(["discovery", "research"] as const)("finds a distant method alongside the experiment in %s", async mode => {
    const vault = port();
    const baseline = await searchWorkspaceNotes(vault, WS, question, 4, question, mode);
    expect(baseline[1].snippet).not.toContain(passage);
    const hits = await searchWorkspaceNotes(vault, WS, question, 4, question, mode,
      Promise.resolve({ok: true, items: [original]}));
    expect(hits[0]).toEqual(baseline[0]);
    expect(hits[1]).toMatchObject({path: method, score: baseline[1].score, lines: "2-4"});
    expect(hits[1].snippet).toContain(passage);
    expect(hits[1].snippet).not.toContain("PAPER_ONLY");
    expect(hits[1].snippet.length).toBeLessThanOrEqual(1200);
    expect(vault.read).toHaveBeenCalledTimes(2);
  });

  it.each([
    {ok: false, items: [original]},
    {ok: true, items: [{...original, kind: "synthesis"}]},
    {ok: true, items: [{...original, freshness_state: "stale"}]},
    {ok: true, items: [{...original, truth_state: "derived"}]},
    {ok: true, items: [{...original, source_span_ids: ["SPAN-b1234567"]}]},
    {ok: true, items: [{...original, locator: {...original.locator, locator_status: "approximate"}}]},
    {ok: true, items: [{...original, detail: "phase delay phase delay"}]},
    {ok: true, items: [original, {...original, locator: {...original.locator, source_id: 8}}]},
    {ok: true, items: [original, {...original, kind: "search_hit", locator: {...original.locator, source_id: 8}}]},
    {ok: true, items: [...Array(12).fill({kind: "synthesis"}), original]},
  ])("retains the question window for weak or inadmissible evidence %#", async pack => {
    const hits = await searchWorkspaceNotes(port(), WS, question, 4, question, "discovery", Promise.resolve(pack));
    expect(hits[1].snippet).toContain(header);
    expect(hits[1].snippet).not.toContain(passage);
  });

  it("keeps exact names, requested measurements, dated notes, the leader and Search unchanged", async () => {
    const pack = Promise.resolve({ok: true, items: [original]});
    for (const [q, mode] of [[question, "search"], [question + " method.md", "discovery"],
      ["42 mm " + question, "research"], [question + " Check 42 mm.", "research"]] as const) {
      const hits = await searchWorkspaceNotes(port(), WS, q, 4, q, mode, pack);
      expect(hits.find(hit => hit.path === method)?.snippet).toContain(header);
    }
    const records = vaultWith({[method]: methodText, [experiment]: methodText}, 2);
    const hits = await searchWorkspaceNotes(records, WS, question, 4, question, "discovery", pack);
    expect(hits.map(hit => hit.path)).toEqual([method, experiment]);
    expect(hits.every(hit => hit.snippet.includes(header))).toBe(true);
  });

  it.each(["42mm", "42개", "13ns", "42도를", "10Hz", "10fps", "42dB", "12GB", "4프레임"])("keeps an attached measurement %s", async unit => {
    const q = "Sensor drift: check " + unit + " result";
    const direct = "Sensor drift. Measured " + unit + " REJECTED";
    const vault = vaultWith({[experiment]: direct, [method]: direct + "\n" + methodText});
    const hits = await searchWorkspaceNotes(vault, WS, q, 4, q, "research", Promise.resolve({ok: true, items: [original]}));
    expect(hits[1].snippet).toContain(direct);
  });

  it("keeps an operation across different Korean particles", async () => {
    const direct = "Sensor drift: 깊이 보정은 FAIL";
    const q = "Sensor drift 실험에서 깊이 보정을 비교해줘";
    const vault = vaultWith({[experiment]: direct, [method]: methodText.replace(header, direct)
      .replace(passage, "Sensor drift: phase delay spectral leakage accumulates.")});
    const hits = await searchWorkspaceNotes(vault, WS, q, 4, q, "discovery", Promise.resolve({ok: true, items: [original]}));
    expect(hits[1].snippet).toContain(direct);
  });

  it.each(["2D", "3D", "2DGS", "3dgs", "View42", "Scan8D"])("keeps %s searchable with a search_hit", async id => {
    const q = id + " " + question;
    const pack = Promise.resolve({ok: true, items: [{...original, kind: "search_hit"}]});
    const hits = await searchWorkspaceNotes(port(), WS, q, 4, q, "research", pack);
    expect(hits[1].snippet).toContain(passage);
  });

  it.each([true, false])("keeps the operation even if absent from the paper (%s)", async named => {
    const q = "Sensor drift: compare the fusion step";
    const direct = "Sensor drift needs the fusion step.";
    const vault = vaultWith({[experiment]: direct, [method]: direct + "\n" + methodText});
    const pack = Promise.resolve({ok: true, items: [named ? {...original, detail: "Fusion step. " + original.detail} : original]});
    const hits = await searchWorkspaceNotes(vault, WS, q, 4, q, "research", pack);
    expect(hits[1].snippet).toContain(direct);
  });

  it.each([true, false])("keeps the original if equal gains disagree across passages in one file (%s)", async same => {
    const accepted = methodText.replace(passage, passage + " ACCEPTED");
    const rejected = methodText.replace(passage, passage + " REJECTED");
    const files = same ? {[method]: accepted + "\n" + rejected} : {[method]: accepted, [WS + "/other.md"]: rejected};
    const vault = vaultWith({[experiment]: header, ...files});
    const hits = await searchWorkspaceNotes(vault, WS, question, 4, question, "discovery",
      Promise.resolve({ok: true, items: [original]}));
    expect(hits.length).toBe(same ? 2 : 3);
    expect(hits.every(hit => hit.snippet.includes(header))).toBe(true);
  });
});

describe("buildWorkspaceNotesBlock", () => {
  it("is empty when nothing matched, so no stray block reaches the prompt", () => {
    expect(buildWorkspaceNotesBlock([])).toBe("");
  });

  it("labels each note with its path and says whose words these are", () => {
    const block = buildWorkspaceNotesBlock([
      { path: `${WS}/Research Notes/a.md`, score: 1, snippet: "my earlier conclusion" },
    ]);
    expect(block).toContain('<note path="01_Workspaces/COLMAP free GS/Research Notes/a.md">');
    expect(block).toContain("my earlier conclusion");
    // The distinction that changes what a correct answer looks like.
    expect(block).toMatch(/wrote themselves|their working notes/i);
    expect(block).toMatch(/not established fact/i);
  });

  it("escapes a path that would otherwise break the attribute", () => {
    const block = buildWorkspaceNotesBlock([
      { path: `${WS}/a "quoted" & <odd>.md`, score: 1, snippet: "x" },
    ]);
    expect(block).toContain("&quot;quoted&quot;");
    expect(block).toContain("&amp;");
    expect(block).not.toMatch(/<odd>/);
  });
});
