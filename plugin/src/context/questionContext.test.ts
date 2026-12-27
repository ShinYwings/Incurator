import { describe, expect, it } from "vitest";
import { buildRetrievalQuery, isReferentialFollowup, markdownFollowupQuestion } from "./questionContext";

describe("current selection for retrieval", () => {
  it("bounds the selection before the typed question and keeps process arguments valid", () => {
    const question = "이게 뭐야? 내가 쓴 관련 노트가 있어?";
    const query = buildRetrievalQuery("x".repeat(599) + "🪐later", question);
    expect(query).toBe("x".repeat(599) + "\n\n" + question);
    expect(buildRetrievalQuery("  alpha\0beta  ", question)).toBe("alpha beta\n\n" + question);
    expect(buildRetrievalQuery("  ", question)).toBe(question);
  });
});

describe("same-note reading follow-ups", () => {
  const previous = { question: "방사휘도에 대한 결론은?", filePath: "A/Note.md" };
  it.each(["그럼 그 근거는?", "그 근거는 뭐야?", "그 부분을 좀 더 자세히 설명해줘", "왜?", "이건 어떤 개념이야?",
    "What is the evidence for that?", "How so?", "What about this?", "Could you explain that in more detail?"])(
    "keeps the topic only on a known matching path for %s", question => {
      expect(isReferentialFollowup(question)).toBe(true);
      expect(markdownFollowupQuestion(question, previous.filePath, previous)).toBe(previous.question);
      expect(markdownFollowupQuestion(question, "B/Note.md", previous)).toBe(question);
      expect(markdownFollowupQuestion(question, undefined, { question: previous.question })).toBe(question);
      expect(markdownFollowupQuestion(question, previous.filePath)).toBe(question);
    });
  it.each(["그럼 손실함수는?", "그 부분을 고쳐줘", "왜? [[다른 글]]", "What about Gaussian splats?",
    "What is the evidence for that? See p. 17.", "Why is L1 better?", "Eq. (3)?"])(
    "keeps concrete subjects, links and commands intact for %s", question => {
      expect(isReferentialFollowup(question)).toBe(false);
      expect(markdownFollowupQuestion(question, previous.filePath, previous)).toBe(question);
    });
});
