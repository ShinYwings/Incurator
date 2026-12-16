import { describe, expect, it } from "vitest";
import {
  DEFAULT_SETTINGS,
  getDefaultModel,
  getModelOption,
  modelSupportsVision,
  normalizeModelEffort,
  normalizePluginModelEffort,
  type ModelCatalogue,
  type PluginSettings,
} from "../types";
import { getBundledModelCatalogue, getLaunchEffort, resolveBundledModel } from "./bundledModelCatalogue";

const catalogue: ModelCatalogue = {
  antigravity: [
    {
      id: "gemini-fast",
      label: "Gemini Fast",
      supportsVision: true,
    },
    {
      id: "gemini-think",
      label: "Gemini Think",
      supportsVision: true,
    },
  ],
};

describe("model catalogue helpers", () => {
  it("uses the backend catalogue shape for known models", () => {
    expect(getModelOption(catalogue, "antigravity", "gemini-fast")?.label).toBe(
      "Gemini Fast"
    );
  });

  it("picks the flash-tier backend default", () => {
    expect(getDefaultModel(catalogue, "antigravity")).toBe("gemini-fast");
  });

  it("treats custom models as vision-capable unless backend says otherwise", () => {
    expect(modelSupportsVision(catalogue, "antigravity", "custom-model")).toBe(true);
  });

  it("defaults Incurator imports to reference mode", () => {
    expect(DEFAULT_SETTINGS.incuratorDefaultImportMode).toBe("reference");
  });

  it("loads the backend models.json catalogue at plugin build time", () => {
    const bundled = getBundledModelCatalogue();
    // The catalogue's FIRST entry per provider IS the default, so this order is
    // a behavioural assertion, not cosmetic.
    expect(getDefaultModel(bundled, "antigravity")).toBe("gemini-4-hydrogen");
    expect(bundled.openai?.map((model) => model.id)).toEqual([
      "gpt-6.2-sol", "gpt-6.3-astra", "gpt-6.2-astra", "gpt-6.1-sol", "gpt-6.1-terra",
      "gpt-6-astra", "gpt-6-sol", "gpt-6-luna", "gpt-5.6-luna", "gpt-5.6-sol", "gpt-5.6-terra",
    ]);
    expect(bundled.openai?.[0]).toMatchObject({
      contextWindow: 500000, efforts: ["low", "medium", "high", "xhigh", "max", "ultra"],
      defaultEffort: "low",
    });
    expect(bundled.claude?.[0]).toMatchObject({id: "claude-opus-5-5", defaultEffort: "medium"});
    expect(getModelOption(bundled, "claude", "claude-haiku-4-5")).toMatchObject({ efforts: [], defaultEffort: "" });
    expect(getModelOption(bundled, "antigravity", "gemini-4-neon")?.efforts).toContain("xhigh");
    expect(getModelOption(bundled, "antigravity", "gemini-4-carbon")?.efforts).not.toContain("xhigh");
    for (const id of ["qwen3.5:4b", "qwen3.5:9b", "gemma4:e4b", "gemma4:12b"]) {
      expect(modelSupportsVision(bundled, "ollama", id)).toBe(true);
    }
    expect(DEFAULT_SETTINGS.codexReasoningEffort).toBe("low");
    expect(DEFAULT_SETTINGS.claudeEffort).toBe("medium");
  });

  it.each(["gpt-5.6-sol", "gpt-5.6-terra"])("preserves saved effort for %s", (model) => {
    const settings: PluginSettings = { ...DEFAULT_SETTINGS, provider: "openai", model, codexReasoningEffort: "ultra" };
    expect(normalizePluginModelEffort(settings, getBundledModelCatalogue(), false)).toBe(false);
    expect(getLaunchEffort("openai", model, settings)).toBe("ultra");
  });

  it("replaces only previous presets and preserves current effort and custom IDs", () => {
    expect(resolveBundledModel("antigravity", "gemini-3.8-flash")).toBe("gemini-4-hydrogen");
    expect(resolveBundledModel("antigravity", "claude-sonnet-4-6")).toBe("claude-sonnet-5-5");
    expect(resolveBundledModel("claude", "claude-sonnet-4-6")).toBe("claude-sonnet-4-6");
    expect(resolveBundledModel("antigravity", "gemini-4-neon-xhigh")).toBe("gemini-4-neon-xhigh");
    expect(resolveBundledModel("deepseek", "deepseek-v4-flash-vision-exp")).toBe("deepseek-flash");
    expect(resolveBundledModel("openai", "custom-model")).toBe("custom-model");
    expect(resolveBundledModel("ollama", "gemini-3.8-flash")).toBe("gemini-3.8-flash");
    const settings = { ...DEFAULT_SETTINGS, agentEffort: "high", model: resolveBundledModel("antigravity", "gemini-3.8-flash") };
    normalizePluginModelEffort(settings, getBundledModelCatalogue(), false);
    expect(settings.agentEffort).toBe("high");
  });

  it("normalizes effort by transition intent and clears no-effort models", () => {
    const option = {
      id: "sol",
      label: "Sol",
      supportsVision: true,
      efforts: ["low", "medium", "high"],
      defaultEffort: "low",
    };
    expect(normalizeModelEffort(option, "medium", false)).toBe("medium");
    expect(normalizeModelEffort(option, "medium", true)).toBe("low");
    expect(normalizeModelEffort(option, "invalid", false)).toBe("low");
    expect(normalizeModelEffort({ ...option, efforts: [], defaultEffort: "" }, "high", false)).toBe("");
  });

  it("normalizes the provider-specific persisted effort slot", () => {
    const bundled = getBundledModelCatalogue();
    const settings = {
      ...DEFAULT_SETTINGS,
      provider: "openai" as const,
      model: "gpt-6.2-sol",
      codexReasoningEffort: "medium" as const,
    };
    expect(normalizePluginModelEffort(settings, bundled, true)).toBe(true);
    expect(settings.codexReasoningEffort).toBe("low");

    settings.provider = "claude" as never;
    settings.model = "claude-haiku-4-5";
    settings.claudeEffort = "high";
    expect(normalizePluginModelEffort(settings, bundled, false)).toBe(true);
    expect(settings.claudeEffort).toBe("");
  });
});
