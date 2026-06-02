import type { Surface } from "../a2ui/types";

export type Item =
  | { kind: "user"; id: string; text: string }
  | { kind: "agent"; id: string; text: string }
  | { kind: "surface"; id: string; surface: Surface };

export interface TimelineState {
  items: Item[];
  activeTool: string | null;
  seenSurfaceIds: Set<string>;
}

export function emptyTimeline(): TimelineState {
  return { items: [], activeTool: null, seenSurfaceIds: new Set() };
}

// Minimal shape of the AG-UI events we consume (camelCase on the wire).
export interface AguiEvent {
  type: string;
  messageId?: string;
  delta?: string | unknown[];
  toolCallId?: string;
  toolCallName?: string;
  [k: string]: unknown;
}

export function reduce(state: TimelineState, ev: AguiEvent): TimelineState {
  switch (ev.type) {
    case "TEXT_MESSAGE_START": {
      const items = [...state.items, { kind: "agent" as const, id: ev.messageId!, text: "" }];
      return { ...state, items };
    }
    case "TEXT_MESSAGE_CONTENT": {
      const items = state.items.map((it) =>
        it.kind === "agent" && it.id === ev.messageId
          ? { ...it, text: it.text + (typeof ev.delta === "string" ? ev.delta : "") } : it);
      return { ...state, items };
    }
    case "TOOL_CALL_START":
      return { ...state, activeTool: (ev.toolCallName as string) ?? null };
    case "TOOL_CALL_END":
      return { ...state, activeTool: null };
    case "STATE_DELTA":
    case "STATE_SNAPSHOT": {
      const surfaces = extractSurfaces(ev);
      if (!surfaces) return state;
      const seen = new Set(state.seenSurfaceIds);
      const additions: Item[] = [];
      for (const surf of surfaces) {
        if (!seen.has(surf.id)) {
          seen.add(surf.id);
          additions.push({ kind: "surface", id: surf.id, surface: surf });
        }
      }
      if (!additions.length) return { ...state, seenSurfaceIds: seen };
      return { ...state, items: [...state.items, ...additions], seenSurfaceIds: seen };
    }
    default:
      return state;
  }
}

function extractSurfaces(ev: AguiEvent): Surface[] | null {
  const snap = ev.snapshot as { surfaces?: Surface[] } | undefined;
  if (snap && Array.isArray(snap.surfaces)) return snap.surfaces;
  const delta = ev.delta;
  if (Array.isArray(delta)) {
    for (const op of delta as Array<{ path?: string; value?: unknown }>) {
      if (op && op.path === "/surfaces" && Array.isArray(op.value)) return op.value as Surface[];
    }
  }
  return null;
}

export function addUserMessage(state: TimelineState, text: string): TimelineState {
  const id = `u-${state.items.length}-${text.length}`;
  return { ...state, items: [...state.items, { kind: "user", id, text }] };
}

// Surface a client-side notice (e.g. a connection failure) as an agent bubble so
// problems are visible in the UI instead of only in the console.
export function addNotice(state: TimelineState, text: string): TimelineState {
  const id = `notice-${state.items.length}`;
  return { ...state, items: [...state.items, { kind: "agent", id, text }] };
}
