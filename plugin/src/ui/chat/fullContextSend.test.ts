import { describe, expect, it, vi } from "vitest";

vi.mock("obsidian", () => ({
  ItemView: class {}, MarkdownView: class {}, Modal: class {}, SuggestModal: class {},
  FuzzySuggestModal: class {}, Plugin: class {}, PluginSettingTab: class {}, TFile: class {},
  Component: class {}, MarkdownRenderChild: class {}, Notice: class {}, setIcon: vi.fn(),
}));
vi.mock("../externalPdfView", () => ({ ExternalPdfView: class {}, EXTERNAL_PDF_VIEW_TYPE: "external-pdf" }));
vi.mock("../diffViewer", () => ({ DiffViewer: class {} }));
vi.mock("../externalPdfRegistry", () => ({ registerExternalPdf: vi.fn() }));

import { TFile } from "obsidian";
import { ChatSidebarView } from "./ChatSidebarView";
import { DEFAULT_SETTINGS } from "../../types";
import type { LLMMessage, StreamChunk } from "../../types";

const draft = "FIRST_10\n" + "초안 ".repeat(13000) + "\nMIDDLE_20\n" + "더보기 ".repeat(11000) + "LAST_30";
const note = {label:"Draft.md", filePath:"Lab/Draft.md", viewType:"markdown", isVisible:true, isActive:true, content:draft};

// Capture the real Send boundary, including assembly, materialization, any
// intermediate reads, normal streaming, persisted snapshots and Stop.
function sidebar(question = "이 노트 전체를 분석해줘", tabs = [note]) {
  const view: any = Object.create(ChatSidebarView.prototype);
  const packets: {text:string; read:boolean; signal?:AbortSignal}[] = [];
  const saved: string[] = [];
  const streamChat = vi.fn(async (messages: LLMMessage[], onChunk: (chunk: StreamChunk) => void, opts: any) => {
    const text = JSON.stringify(messages);
    const read = opts.toolPolicy === "none";
    packets.push({text, read, signal:opts.signal});
    const output = read ? "Observation " + (text.match(/[A-Z]+_\d+/g) ?? []).join(" ") : "Final answer";
    onChunk({text:output,done:true});
    return output;
  });
  Object.assign(view, {
    plugin: {
      settings:{...DEFAULT_SETTINGS,provider:"openai",model:"test",maxContextLength:32000,incuratorEnabled:false,sidechatKnowledgeEnabled:false},
      getAvailableModels:()=>({}), assertActivePluginBundle:vi.fn(), readVaultNote:async()=>null,
      refreshActiveContext:()=>({openTabs:tabs}), llmClient:{streamChat,abort:vi.fn()},
    },
    app:{workspace:{getLeavesOfType:()=>[]},vault:{}}, activeContextIncludedKeys:new Set(),activeContextExcludedKeys:new Set(),
    inputEl:{value:question,style:{}}, messages:[], pendingContextRefs:[], sendBtn:{setAttribute:vi.fn()},
    renderContextChips:vi.fn(), renderMessages:vi.fn(), renderAssistantMessage:vi.fn(),
    setPrepareStatus:vi.fn(), loadCursorStyleRules:()=>"", maybeAutoOpenDiff:vi.fn(),
    persistCurrentSession:()=>saved.push(JSON.stringify(view.messages)),
  });
  return {view, packets, saved, streamChat};
}

describe("complete reading on Send", () => {
  it.each(["tab","attachment","pin"])("uses every part of the original %s without persisting the intermediate text", async source => {
    const {view,packets,saved} = sidebar("이 문서 전체를 요약해줘",source==="tab" ? [note] : []);
    if (source==="attachment") view.pendingContextRefs=[{type:"file",label:"📄 Draft.md",content:draft}];
    if (source==="pin") {
      const file = Object.assign(new TFile(),{path:note.filePath});
      view.app.vault.getAbstractFileByPath=()=>file;
      view.readCurrentVaultFileContent=async()=>draft;
      view.pendingContextRefs=[{type:"file",filePath:note.filePath,label:note.label,content:"STALE_44",isPinned:true}];
    }
    await view.handleSend();
    expect(packets.filter(p=>p.read).length).toBeGreaterThan(1);
    expect(packets.at(-1)?.read).toBe(false);
    for(const fact of ["FIRST_10","MIDDLE_20","LAST_30"]) expect(packets.at(-1)?.text).toContain(fact);
    expect(packets.some(p=>p.text.includes("STALE_44"))).toBe(false);
    expect(saved.some(s=>s.includes("Observation") || s.includes(JSON.stringify(draft).slice(1,-1)))).toBe(false);
    expect(view.messages.at(-1).content).toBe("Final answer");
  });

  it("keeps an ordinary question single-pass and a small full note verbatim once", async () => {
    for (const [question,content] of [["MIDDLE의 뜻은?",draft],["Analyze the entire note","UNIQUE_42"]]) {
      const {view,packets}=sidebar(question,[{...note,content}]);
      await view.handleSend();
      expect(packets).toHaveLength(1);
      expect(packets[0].text).toContain(question);
      if (content==="UNIQUE_42") expect(packets[0].text.match(/UNIQUE_42/g)).toHaveLength(1);
    }
  });

  it("keeps a long conversation available and earlier corrections reachable without a note", async () => {
    const {view,packets}=sidebar("What was the revised value?",[]);
    const previous = [{role:"user",content:"OLD_1 " + "detail ".repeat(10000) + " CORRECTED_2"},
      {role:"assistant",content:"<think>SECRET_6</think>Agreed."},
      {role:"user",content:"Latest exchange"}, {role:"assistant",content:"Recent reply"}];
    view.messages=[...previous];
    await view.handleSend();
    expect(packets.length).toBeGreaterThan(1);
    expect(packets.at(-1)?.text).toContain("CORRECTED_2");
    expect(packets.at(-1)?.text).toContain("Recent reply");
    expect(packets.some(p=>p.text.includes("SECRET_6"))).toBe(false);
    expect(view.messages.slice(0,previous.length)).toEqual(previous);
  });

  it.each(["stop","close","switch","model"])("does not launch another request after %s during a read",async action=>{
    const {view,streamChat}=sidebar();
    let signal: AbortSignal | undefined;
    streamChat.mockImplementationOnce(async (_,onChunk,opts)=>{
      signal=opts.signal;
      if(action==="stop") await view.handleSend();
      if(action==="close") await view.onClose();
      if(action==="switch"){
        view.plugin.sessionData={};
        view.activateChatSession({id:"B",messages:[]});
      }
      if(action==="model")view.plugin.settings.model="another";
      onChunk({text:"late",done:true});
      return "late";
    });
    await view.handleSend();
    expect(streamChat.mock.calls[0][2].toolPolicy).toBe("none");
    expect(streamChat).toHaveBeenCalledOnce();
    if(action!=="model")expect(signal?.aborted).toBe(true);
    expect(JSON.stringify(view.messages)).not.toContain("late");
    expect(view.maybeAutoOpenDiff).not.toHaveBeenCalled();
  });

  it("can move a direct whole note into the read pass as the answer grows",async()=>{
    const content = "raw ".repeat(4600)+"LAST_30";
    const {view,streamChat,packets}=sidebar("Analyze the entire note", [{...note,content}]);
    streamChat.mockImplementationOnce(async (messages,cb,opts)=>{
      expect(opts.toolPolicy).not.toBe("none");
      expect(JSON.stringify(messages)).toContain("LAST_30");
      const reply="answer ".repeat(1600);
      cb({text:reply,done:true,truncated:true});
      return reply;
    });
    await view.handleSend();
    expect(packets.some(p=>p.read && p.text.includes("LAST_30"))).toBe(true);
    expect(packets.at(-1)?.read).toBe(false);
    expect(view.messages.at(-1).content.endsWith("Final answer")).toBe(true);
  });

  it("does not send the first batch to a host selected during bundle verification",async()=>{
    const {view,streamChat}=sidebar();
    Object.assign(view.plugin.settings,{provider:"ollama",ollamaHost:"host-A"});
    view.plugin.assertActivePluginBundle=async()=>{ view.plugin.settings.ollamaHost="host-B"; };
    await view.handleSend();
    expect(streamChat).not.toHaveBeenCalled();
  });

  it("reads only the original document if focus moves while verifying the bundle",async()=>{
    const {view,packets}=sidebar();
    const switched = {...note,filePath:"Other.md",content:"PRIVATE_99"};
    view.plugin.assertActivePluginBundle=async()=>{
      view.plugin.refreshActiveContext=()=>({openTabs:[switched]});
    };
    await view.handleSend();
    expect(packets.at(-1)?.text).toContain("LAST_30");
    expect(packets.some(p=>p.text.includes("PRIVATE_99"))).toBe(false);
  });

  it("consumes only the original attachments and clears an already processed pinned crop",async()=>{
    const {view,packets}=sidebar("Explain this excerpt",[]);
    const crop={type:"pdf-page",label:"Example (Crop)",content:"caption",isPinned:true,pendingCropBase64:"crop"};
    const next={type:"file",label:"Next.md",content:"PRIVATE_99"};
    view.pendingContextRefs=[crop];
    view.mainChatModelSupportsVision=()=>true;
    view.plugin.assertActivePluginBundle=async()=>{ view.pendingContextRefs.push(next); };
    await view.handleSend();
    expect(packets).toHaveLength(1);
    expect(packets[0].text).not.toContain("PRIVATE_99");
    expect(crop.pendingCropBase64).toBeUndefined();
    expect(view.pendingContextRefs).toEqual([crop,next]);
  });

  it("resumes a cut-off whole answer with the same evidence, or asks for it after reopening",async()=>{
    const {view,packets,streamChat}=sidebar();
    Object.assign(view.plugin.settings,{provider:"ollama",ollamaHost:"host-A"});
    const respond = streamChat.getMockImplementation()!;
    let answer=0;
    streamChat.mockImplementation(async (messages,cb,opts)=>{
      if (opts.toolPolicy==="none" || answer>=4) return respond(messages,cb,opts);
      const text="part " + ++answer;
      cb({text,done:true,truncated:true});
      return text;
    });
    await view.handleSend();
    const partial=view.messages.at(-1);
    expect(partial.truncated).toBe(true);
    const saved=view.cloneMessages(view.messages);
    const switched={...note,filePath:"Other.md",content:"PRIVATE_99"};
    view.plugin.refreshActiveContext=()=>({openTabs:[switched]});
    packets.length=0;
    // A manual retry creates a new turn but the original evidence is still private to host A.
    view.plugin.settings.ollamaHost="host-B";
    await view.continueTruncatedMessage(partial);
    expect(packets).toHaveLength(0);
    expect(partial.truncated).toBe(true);
    view.plugin.settings.ollamaHost="host-A";
    await view.continueTruncatedMessage(partial);
    expect(packets).toHaveLength(1);
    expect(packets[0].text).toContain("LAST_30");
    expect(packets[0].text).not.toContain("PRIVATE_99");
    view.messages=saved;
    packets.length=0;
    await view.continueTruncatedMessage(saved.at(-1));
    expect(packets).toHaveLength(0);
    expect(saved.at(-1).content).toContain("original");
    expect(JSON.stringify(saved)).not.toContain("Observation");
  });

  it("claims a Send before setup, and never starts a second prompt during the wait",async()=>{
    const {view,packets}=sidebar("Explain the result",[]);
    await Promise.all([view.handleSend(),view.handleSend()]);
    expect(packets).toHaveLength(1);
    expect(view.messages).toHaveLength(2);
  });

  it("stops before synthesis after a partial middle answer",async()=>{
    const {view,streamChat,packets}=sidebar();
    streamChat.mockImplementationOnce(async (_,cb)=>{
      cb({text:"partial",truncated:true,done:true});return "partial";
    });
    await view.handleSend();
    expect(packets).toHaveLength(0);
    expect(view.messages.at(-1).content).toContain("❌");
    expect(view.messages.at(-1).isStreaming).toBe(false);
  });
});
