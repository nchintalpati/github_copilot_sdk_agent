import { useCallback, useMemo, useRef, useState } from "react";
import { HttpAgent, type AgentSubscriber } from "@ag-ui/client";
import {
  addNotice, addUserMessage, emptyTimeline, reduce,
  type AguiEvent, type TimelineState,
} from "./timeline";

// @ag-ui/client's HttpAgent stores `this.fetch = fetch` and calls it as a method,
// which makes the browser's native fetch throw "Illegal invocation" (its `this` is
// no longer the global object). Pass a wrapper that always calls the global fetch.
const boundFetch: typeof fetch = (input, init) => fetch(input, init);

function uid(): string {
  return Math.random().toString(36).slice(2) + Date.now().toString(36);
}

export function useAguiChat(url = "/chat") {
  const agent = useMemo(() => new HttpAgent({ url, fetch: boundFetch }), [url]);
  const [state, setState] = useState<TimelineState>(emptyTimeline());
  const [running, setRunning] = useState(false);
  const stateRef = useRef(state);
  stateRef.current = state;

  const apply = useCallback((ev: AguiEvent) => {
    setState((s) => {
      const next = reduce(s, ev);
      stateRef.current = next;
      return next;
    });
  }, []);

  const subscriber: AgentSubscriber = useMemo(() => ({
    onTextMessageStartEvent: ({ event }) => apply(event as unknown as AguiEvent),
    onTextMessageContentEvent: ({ event }) => apply(event as unknown as AguiEvent),
    onToolCallStartEvent: ({ event }) => apply(event as unknown as AguiEvent),
    onToolCallEndEvent: ({ event }) => apply(event as unknown as AguiEvent),
    onStateSnapshotEvent: ({ event }) => apply(event as unknown as AguiEvent),
    onStateDeltaEvent: ({ event }) => apply(event as unknown as AguiEvent),
    onRunErrorEvent: ({ event }) => {
      const msg = (event as { message?: string }).message ?? "the agent run failed";
      setState((s) => addNotice(s, `⚠️ ${msg}`));
      setRunning(false);
    },
    onRunFinishedEvent: () => setRunning(false),
  }), [apply]);

  const send = useCallback(async (text: string) => {
    if (!text.trim() || running) return;
    setState((s) => addUserMessage(s, text));
    agent.messages.push({ id: uid(), role: "user", content: text });
    setRunning(true);
    try {
      await agent.runAgent({ runId: uid() }, subscriber);
    } catch (e) {
      setState((s) => addNotice(
        s,
        `⚠️ Couldn't reach the RepoChat backend at "${url}". Is the server running ` +
        `(python -m debug_assistant.server) and is the dev proxy pointing at its port? ` +
        `[${e instanceof Error ? e.message : String(e)}]`,
      ));
      setRunning(false);
    }
  }, [agent, running, subscriber]);

  // Kick off the conversation (agent greets + shows the picker) with an opener.
  const start = useCallback(() => { void send("Hi — show me my repositories."); }, [send]);

  return { items: state.items, activeTool: state.activeTool, running, send, start };
}
