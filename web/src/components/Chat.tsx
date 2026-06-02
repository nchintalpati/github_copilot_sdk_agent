import { useEffect, useRef, useState } from "react";
import { useAguiChat } from "../agui/useAguiChat";
import { A2uiSurface } from "../a2ui/A2uiSurface";
import { PreparingCard } from "./PreparingCard";

export function Chat() {
  const { items, activeTool, running, send, start } = useAguiChat();
  const [draft, setDraft] = useState("");
  const startedRef = useRef(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!startedRef.current) { startedRef.current = true; start(); }
  }, [start]);
  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: "smooth" }); }, [items, activeTool]);

  return (
    <div className="app">
      <div className="thread">
        {items.map((it) => {
          if (it.kind === "user") return <div key={it.id} className="bubble-user">{it.text}</div>;
          if (it.kind === "agent") return <div key={it.id} className="bubble-agent">{it.text}</div>;
          return (
            <A2uiSurface key={it.id} surface={it.surface}
              onAction={(_name, ctx) => { const p = (ctx as any).prompt; if (p) void send(String(p)); }} />
          );
        })}
        {activeTool && <PreparingCard tool={activeTool} />}
        <div ref={bottomRef} />
      </div>
      <form className="composer" onSubmit={(e) => { e.preventDefault(); void send(draft); setDraft(""); }}>
        <input value={draft} onChange={(e) => setDraft(e.target.value)}
          placeholder="Ask about the repository…" disabled={running} />
        <button type="submit" disabled={running}>Send</button>
      </form>
    </div>
  );
}
