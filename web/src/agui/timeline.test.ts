import { emptyTimeline, reduce, type TimelineState } from "./timeline";

test("accumulates streamed assistant text into one bubble", () => {
  let s: TimelineState = emptyTimeline();
  s = reduce(s, { type: "TEXT_MESSAGE_START", messageId: "m1" });
  s = reduce(s, { type: "TEXT_MESSAGE_CONTENT", messageId: "m1", delta: "Hel" });
  s = reduce(s, { type: "TEXT_MESSAGE_CONTENT", messageId: "m1", delta: "lo" });
  const texts = s.items.filter((i) => i.kind === "agent");
  expect(texts).toHaveLength(1);
  expect((texts[0] as any).text).toBe("Hello");
});

test("appends new surfaces from STATE_DELTA by id, ignoring duplicates", () => {
  let s = emptyTimeline();
  const surfaces = [{ id: "picker-1", kind: "picker", a2ui: [] }];
  s = reduce(s, { type: "STATE_DELTA", delta: [{ op: "add", path: "/surfaces", value: surfaces }] });
  s = reduce(s, { type: "STATE_DELTA", delta: [{ op: "add", path: "/surfaces", value: surfaces }] });
  const surf = s.items.filter((i) => i.kind === "surface");
  expect(surf).toHaveLength(1);
});

test("tracks active tool for the preparing indicator", () => {
  let s = emptyTimeline();
  s = reduce(s, { type: "TOOL_CALL_START", toolCallId: "t1", toolCallName: "select_repository" });
  expect(s.activeTool).toBe("select_repository");
  s = reduce(s, { type: "TOOL_CALL_END", toolCallId: "t1" });
  expect(s.activeTool).toBe(null);
});
