import { describe, expect, it } from "vitest";
import { escapeTableWikilinkAliases, parseAnswerLinkTarget } from "./answerLinkNavigation";

describe("parseAnswerLinkTarget", () => {
  it("parses markdown page links and plain page labels", () => {
    expect(parseAnswerLinkTarget("#page=604")).toEqual({
      kind: "page",
      pageNum: 604,
      pageKind: "physical",
    });
    expect(parseAnswerLinkTarget("", "p.580")).toEqual({
      kind: "page",
      pageNum: 580,
      pageKind: "printed",
    });
    expect(parseAnswerLinkTarget("", "page 19")).toEqual({
      kind: "page",
      pageNum: 19,
      pageKind: "printed",
    });
  });

  it("parses section links from href or rendered text", () => {
    expect(parseAnswerLinkTarget("#section=A4.2")).toEqual({
      kind: "section",
      sectionNumber: "A4.2",
    });
    expect(parseAnswerLinkTarget("", "Section 19.3")).toEqual({
      kind: "section",
      sectionNumber: "19.3",
    });
    expect(parseAnswerLinkTarget("", "§19.3.4")).toEqual({
      kind: "section",
      sectionNumber: "19.3.4",
    });
  });

  it("parses vault note block links from href or rendered locator text", () => {
    expect(parseAnswerLinkTarget("Auto%20Calibration#%5E8f735d")).toEqual({
      kind: "vault",
      linkpath: "Auto Calibration#^8f735d",
    });
    expect(parseAnswerLinkTarget("", "Auto Calibration > ^8f735d")).toEqual({
      kind: "vault",
      linkpath: "Auto Calibration#^8f735d",
    });
  });

  it("ignores ordinary links", () => {
    expect(parseAnswerLinkTarget("https://example.com")).toBeNull();
    expect(parseAnswerLinkTarget("", "Hartley and Zisserman")).toBeNull();
    expect(parseAnswerLinkTarget("Auto Calibration")).toBeNull();
  });
});

describe("assistant table citations", () => {
  it("protects alias separators exactly once, including the header and multiple citations", () => {
    const raw = [
      "| [[기하|Notes]] | Detail |",
      "|:---|---:|",
      "| [[폴더/제목#P11. 증명|§44]] [[B|B]] | [[C\\|C]] |",
      "",
      "[[Outside|Label]]",
    ].join("\n");
    const shown = raw.replace("|Notes", "\\|Notes").replace("|§", "\\|§").replace("|B", "\\|B");
    expect(escapeTableWikilinkAliases(raw)).toBe(shown);
    expect(escapeTableWikilinkAliases(shown)).toBe(shown);
  });

  it("keeps prose, fences, code, math, and incomplete links literal", () => {
    const raw = [
      "A | [[B|C]]", "",
      "~~~text", "| a | b |", "|---|---|", "| [[D|E]] | f |", "~~~",
      "a | b", "--- | :--:", "`[[A|B]]` | $[[x|y]]$", "abc | [[incomplete|x",
    ].join("\n");
    expect(escapeTableWikilinkAliases(raw)).toBe(raw);
    expect(escapeTableWikilinkAliases(raw + "\n[[X|Y]] | z")).toBe(raw + "\n[[X\\|Y]] | z");
  });
});

it("keeps indentation, block boundaries and alias text outside table handling", () => {
  const raw = [
    "    | A | B |", "    |---|---|", "    | [[code|raw]] | x |", "",
    "| A | B |", "|---|---|", "| [[note|cell]] | x |",
    "- [[list|label]]", "# [[heading|label]]", "> [[quote|label]]", "",
    "> | C | D |", "> |---|---|", "> | [[note|quoted]] | d |",
    "[[out|text]]",
  ].join("\n");
  expect(escapeTableWikilinkAliases(raw)).toBe(raw.replace("|cell", "\\|cell").replace("|quoted", "\\|quoted"));
  expect(parseAnswerLinkTarget("A#P11", "B > ^xyz", true)).toBeNull();
  expect(parseAnswerLinkTarget("P11#^abc", "§44", true)).toEqual({kind: "vault", linkpath: "P11#^abc"});
});
