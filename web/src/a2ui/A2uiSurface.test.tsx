import { render, screen, fireEvent } from "@testing-library/react";
import { A2uiSurface } from "./A2uiSurface";
import type { Surface } from "./types";

const picker: Surface = {
  id: "picker-1", kind: "picker",
  a2ui: [
    { version: "v0.9", createSurface: { surfaceId: "picker-1", catalogId: "x", sendDataModel: true } },
    { version: "v0.9", updateComponents: { surfaceId: "picker-1", components: [
      { id: "root", component: "Column", children: ["label", "btn"] },
      { id: "label", component: "Text", text: "me/alpha · Python · ★5", variant: "body" },
      { id: "btn", component: "Button", child: "blabel", variant: "primary",
        action: { event: { name: "select_repo", context: { prompt: "Select repository me/alpha and load it." } } } },
      { id: "blabel", component: "Text", text: "Open" },
    ] } },
    { version: "v0.9", updateDataModel: { surfaceId: "picker-1", value: {} } },
  ],
};

test("renders text and fires action with resolved prompt", () => {
  const onAction = vi.fn();
  render(<A2uiSurface surface={picker} onAction={onAction} />);
  expect(screen.getByText(/me\/alpha/)).toBeInTheDocument();
  fireEvent.click(screen.getByText("Open"));
  expect(onAction).toHaveBeenCalledWith("select_repo",
    { prompt: "Select repository me/alpha and load it." });
});

test("resolves {path} text bindings against the data model", () => {
  const overview: Surface = {
    id: "ov-1", kind: "overview",
    a2ui: [
      { version: "v0.9", createSurface: { surfaceId: "ov-1", catalogId: "x", sendDataModel: true } },
      { version: "v0.9", updateComponents: { surfaceId: "ov-1", components: [
        { id: "root", component: "Text", text: { path: "/full_name" }, variant: "h3" },
      ] } },
      { version: "v0.9", updateDataModel: { surfaceId: "ov-1", value: { full_name: "me/alpha" } } },
    ],
  };
  render(<A2uiSurface surface={overview} onAction={() => {}} />);
  expect(screen.getByText("me/alpha")).toBeInTheDocument();
});
