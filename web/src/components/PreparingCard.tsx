const LABELS: Record<string, string> = {
  list_my_repositories: "Fetching your repositories…",
  select_repository: "Cloning & indexing the repository…",
  ask_copilot: "Copilot is analyzing the code…",
};

export function PreparingCard({ tool }: { tool: string }) {
  return <div className="surface surface-progress a2-caption">⏳ {LABELS[tool] ?? "Working…"}</div>;
}
