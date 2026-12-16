import type { OpenTabContext } from "../types";

// Only an entire enumeration request is safe to answer from tab metadata.
// Filters, writing status and mixed asks need the normal context and model.
export function openListLanguage(question: string): "ko" | "en" | undefined {
  if (question.length > 120 || /[\r\n]/.test(question)) return;
  const text = question.toLowerCase().replace(/[.?!。？！]+$/, "").trim().replace(/\s+/g, " ");
  const ko = text.replace(/ /g, "")
    .replace(/^(?:내가(?:지금|현재)?|(?:지금|현재)(?:내가)?)/, "")
    .replace(/(?:좀?(?:알려|보여|가져와|나열해)(?:줘|주세요)?|뭐있어|뭐가있어|뭐야)$/, "");
  if (/^(?:열린|열려있는|열어둔|열어놓은|열고있는)(?:문서|노트|파일|탭)들?(?:목록|리스트)?만?[을를이가]?$/.test(ko)) return "ko";
  if (/^(?:(?:please )?(?:list|show(?: me)?) (?:my |the )?)?(?:currently )?open (?:documents|notes|files|tabs)$/.test(text)
    || /^what (?:documents|notes|files|tabs) (?:do i have open|are (?:currently )?open)$/.test(text)) return "en";
}

export function formatOpenList(tabs: OpenTabContext[], language: "ko" | "en"): string {
  const ko = language === "ko";
  if (!tabs.length) return ko ? "현재 대화에 포함된 열린 문서가 없습니다." : "No open documents are included in this chat.";
  return tabs.map((tab) => {
    // External readers can return host paths. Keep only the basename and
    // prevent filenames becoming links, edit fences or new chat lines.
    const path = tab.filePath || tab.label;
    const name = /^(?:[\\/]|[a-z]+:|~[\\/])|(?:^|[\\/])\.\.[\\/]/i.test(path)
      ? path.split(/[\\/]/).pop() : path;
    const literal = (name || tab.viewType).replace(/[\r\n]+/g, " ").replace(/`/g, "ˋ")
      .replace(/\[\[/g, "［［").replace(/\]\]/g, "］］");
    const page = tab.pdfPage?.pageNum ?? tab.pageNum;
    const active = tab.isActive ? (ko ? " (활성)" : " (active)") : "";
    return "- `" + literal + "`" + (page ? " p." + page : "") + active;
  }).join("\n");
}
