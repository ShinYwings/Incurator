import type ObsidianAIAgent from "../../main";
import { bindRecipient } from "../agent/llm/bindRecipient";
import type { LLMMessage } from "../types";

/** Bind all reads to one turn. Intermediate text never goes through the
 *  answer renderer, edit parser, local PDF reader or plugin tools. */
export function contextReader(
  plugin: ObsidianAIAgent,
  signal: AbortSignal,
  status: (text: string) => void,
): (messages: LLMMessage[], progress: string) => Promise<string> {
  const { llmClient } = plugin;
  const checkRecipient = bindRecipient(() => plugin.settings);
  const checkOwner = () => {
    signal.throwIfAborted();
    checkRecipient();
    if (llmClient !== plugin.llmClient) {
      throw new Error("The provider or model changed during analysis. Please retry.");
    }
  };

  return async (messages, progress) => {
    checkOwner();
    status(progress);
    // The transport can end with a synthetic done event even after length
    // or filtering events. A cancelled stream can resolve with partial text.
    let failure: string | undefined;
    const text = await llmClient.streamChat(messages, chunk => {
      if (chunk.truncated) failure = "truncated";
      if (chunk.finishReason && chunk.finishReason !== "stop") failure = chunk.finishReason;
      if (chunk.tool_calls?.length || chunk.toolName || chunk.eventType === "tool") failure = "unexpected tool call";
    }, { toolPolicy: "none", expectedLocalPdfDocumentId: null, signal }).catch((error: unknown) => {
      checkOwner();
      throw new Error(`${progress} failed. ${error instanceof Error ? error.message : String(error)}`);
    });
    checkOwner();
    if (failure) throw new Error(`${progress} — incomplete result (${failure}).`);

    // Providers can include status and reasoning in the assembled response.
    // An unfinished block at EOF must not count as supporting evidence.
    const answer = text.replace(/<(think|thinking|thought)>[\s\S]*?(?:<\/\1>|$)/gi, "").trim();
    if (!answer) throw new Error(`${progress} — empty result.`);
    return answer;
  };
}
