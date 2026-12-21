import type { PluginSettings } from "../../types";

// Capture values before the first await. Settings can be mutated in place
// or replaced between reads, provider launches and manual continuations.
export function bindRecipient(settings: () => PluginSettings): () => void {
  const {provider, model, ollamaHost} = settings();
  return () => {
    const current = settings();
    if (provider !== current.provider || model !== current.model) {
      throw new Error("Provider or model changed during the request. Please retry.");
    }
    if (provider === "ollama" && ollamaHost !== current.ollamaHost) {
      throw new Error("Ollama host changed during the request. Please retry.");
    }
  };
}
