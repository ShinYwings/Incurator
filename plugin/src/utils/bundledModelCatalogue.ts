import modelsJson from "../../../backend/src/curator/data/models.json";
import {
  getModelOption, normalizeModelEffort,
  type LLMProvider, type ModelCatalogue, type ModelOption, type PluginSettings,
} from "../types";

type BackendModel = {
  id?: unknown;
  label?: unknown;
  context_window?: unknown;
  supports_vision?: unknown;
  supports_thinking?: unknown;
  efforts?: unknown;
  default_effort?: unknown;
};

type BackendCatalogue = {
  providers?: Record<string, { models?: BackendModel[]; replacements?: Record<string, string> }>;
};

const VALID_PROVIDERS = new Set(["antigravity", "claude", "openai", "ollama", "deepseek"]);

function normalizeModel(model: BackendModel): ModelOption | null {
  if (typeof model.id !== "string" || !model.id) return null;
  const efforts = Array.isArray(model.efforts)
    ? model.efforts.filter((effort): effort is string => typeof effort === "string")
    : [];
  const option: ModelOption = {
    id: model.id,
    label: typeof model.label === "string" && model.label ? model.label : model.id,
    supportsVision: model.supports_vision !== false,
    efforts,
    defaultEffort: typeof model.default_effort === "string" ? model.default_effort : "",
  };
  if (typeof model.context_window === "number") {
    option.contextWindow = model.context_window;
  }
  return option;
}

/** Resolve only declared preset replacements. Users can pin any other exact CLI ID. */
export function resolveBundledModel(provider: LLMProvider, model: string): string {
  const replacements = (modelsJson as BackendCatalogue).providers?.[provider]?.replacements;
  const target = replacements?.[model];
  return typeof target === "string" ? target : model;
}

export function getBundledModelCatalogue(): ModelCatalogue {
  const raw = modelsJson as BackendCatalogue;
  const catalogue: ModelCatalogue = {};
  for (const [provider, info] of Object.entries(raw.providers || {})) {
    if (!VALID_PROVIDERS.has(provider)) continue;
    const models = (info.models || [])
      .map(normalizeModel)
      .filter((model): model is ModelOption => Boolean(model));
    if (models.length > 0) {
      catalogue[provider as keyof ModelCatalogue] = models;
    }
  }
  return catalogue;
}

// A one-off override must not inherit another model's effort or change saved settings.
const launchCatalogue = getBundledModelCatalogue();
export function getLaunchEffort(provider: LLMProvider, model: string, settings: PluginSettings): string {
  const option = getModelOption(launchCatalogue, provider, model);
  const stored = provider === "openai" ? settings.codexReasoningEffort
    : provider === "claude" ? settings.claudeEffort : settings.agentEffort;
  return normalizeModelEffort(option, stored, provider !== settings.provider || model !== settings.model);
}
