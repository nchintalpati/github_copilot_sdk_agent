import type { Binding, CompNode, Surface } from "./types";

type Data = Record<string, unknown>;
type OnAction = (name: string, context: Record<string, unknown>) => void;

function resolve(b: Binding | undefined, data: Data): string {
  if (b == null) return "";
  if (typeof b === "string") return b;
  if ("path" in b) {
    const key = b.path.replace(/^\//, "");
    const v = data[key];
    return v == null ? "" : String(v);
  }
  return "";
}

function resolveContext(
  ctx: Record<string, Binding> | undefined, data: Data,
): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(ctx ?? {})) out[k] = resolve(v, data);
  return out;
}

function flatten(surface: Surface): { byId: Map<string, CompNode>; data: Data } {
  const byId = new Map<string, CompNode>();
  let data: Data = {};
  for (const m of surface.a2ui) {
    if (m.updateComponents) for (const c of m.updateComponents.components) byId.set(c.id, c);
    if (m.updateDataModel) data = m.updateDataModel.value ?? {};
  }
  return { byId, data };
}

function variantClass(prefix: string, variant?: string): string {
  return variant ? `${prefix}-${variant}` : "";
}

function Node({
  id, byId, data, onAction,
}: { id: string; byId: Map<string, CompNode>; data: Data; onAction: OnAction }) {
  const node = byId.get(id);
  if (!node) return null;
  const kids = (node.children ?? []).map((cid) => (
    <Node key={cid} id={cid} byId={byId} data={data} onAction={onAction} />
  ));
  switch (node.component) {
    case "Text":
      return <div className={`a2-text ${variantClass("a2", node.variant)}`}>{resolve(node.text, data)}</div>;
    case "Card":
      return <div className="a2-card">{node.child && <Node id={node.child} byId={byId} data={data} onAction={onAction} />}</div>;
    case "Column":
      return <div className="a2-col">{kids}</div>;
    case "Row":
    case "List":
      return <div className="a2-row">{kids}</div>;
    case "Divider":
      return <div className="a2-divider" />;
    case "Image":
      return <img className="a2-img" src={resolve(node.url, data)} alt="" />;
    case "Button": {
      const labelNode = node.child ? byId.get(node.child) : undefined;
      const label = labelNode ? resolve(labelNode.text, data) : "OK";
      const cls = node.variant === "primary" ? "a2-btn a2-btn-primary"
        : node.variant === "borderless" ? "a2-btn a2-btn-borderless" : "a2-btn";
      return (
        <button className={cls} onClick={() =>
          onAction(node.action!.event.name, resolveContext(node.action!.event.context, data))
        }>{label}</button>
      );
    }
    default:
      return <div>{resolve(node.text, data)}</div>;
  }
}

export function A2uiSurface({ surface, onAction }: { surface: Surface; onAction: OnAction }) {
  const { byId, data } = flatten(surface);
  if (!byId.has("root")) return null;
  return (
    <div className={`surface surface-${surface.kind}`}>
      <Node id="root" byId={byId} data={data} onAction={onAction} />
    </div>
  );
}
