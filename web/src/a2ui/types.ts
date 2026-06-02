export type Binding = string | { path: string };

export interface CompNode {
  id: string;
  component: string;
  text?: Binding;
  variant?: string;
  child?: string;
  children?: string[];
  url?: Binding;
  direction?: string;
  action?: { event: { name: string; context?: Record<string, Binding> } };
}

export interface A2uiMessage {
  version: string;
  createSurface?: { surfaceId: string; catalogId: string; sendDataModel?: boolean };
  updateComponents?: { surfaceId: string; components: CompNode[] };
  updateDataModel?: { surfaceId: string; value: Record<string, unknown> };
}

export interface Surface {
  id: string;
  kind: string;
  a2ui: A2uiMessage[];
}
