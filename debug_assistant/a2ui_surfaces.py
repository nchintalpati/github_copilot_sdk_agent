"""Deterministic builders for A2UI v0.9 generative-UI surfaces.

Each builder returns a surface dict ``{"id", "kind", "a2ui": [messages...]}`` whose
``a2ui`` message list is a valid A2UI v0.9 stream (createSurface / updateComponents /
updateDataModel). Surfaces are appended to ADK session state and streamed to the
browser; the custom React renderer interprets the same message list.
"""
from __future__ import annotations

from typing import Iterable

from a2ui.schema.constants import VERSION_0_9
from a2ui.schema.manager import A2uiSchemaManager
from a2ui.basic_catalog.provider import BasicCatalog

from .github_repos import RepoDetail, RepoSummary

_MANAGER = A2uiSchemaManager(
    version=VERSION_0_9,
    catalogs=[BasicCatalog.get_config(version=VERSION_0_9)],
)
_CATALOG = _MANAGER.get_selected_catalog()
CATALOG_ID = _CATALOG.catalog_id
_VERSION_TAG = "v0.9"


def validate(messages: list[dict]) -> None:
    """Raise ValueError if the A2UI message list is not spec-valid."""
    _CATALOG.validator.validate(messages)


def _surface(surface_id: str, components: list[dict], data: dict) -> list[dict]:
    return [
        {"version": _VERSION_TAG, "createSurface": {
            "surfaceId": surface_id, "catalogId": CATALOG_ID, "sendDataModel": True}},
        {"version": _VERSION_TAG, "updateComponents": {
            "surfaceId": surface_id, "components": components}},
        {"version": _VERSION_TAG, "updateDataModel": {
            "surfaceId": surface_id, "value": data}},
    ]


def _text(node_id: str, text, variant: str = "body") -> dict:
    return {"id": node_id, "component": "Text", "text": text, "variant": variant}


def _button(node_id: str, label_id: str, action_name: str, prompt: str,
            variant: str = "default") -> dict:
    return {"id": node_id, "component": "Button", "child": label_id, "variant": variant,
            "action": {"event": {"name": action_name, "context": {"prompt": prompt}}}}


def repo_picker(repos: Iterable[RepoSummary], seq: int) -> dict:
    sid = f"picker-{seq}"
    repos = list(repos)
    components: list[dict] = [
        {"id": "root", "component": "Card", "child": "col"},
        {"id": "col", "component": "Column", "children": ["title", "list"]},
        _text("title", "Pick a repository to explore", "h4"),
        {"id": "list", "component": "Column",
         "children": [f"repo-{i}" for i in range(len(repos))]},
    ]
    for i, r in enumerate(repos):
        label = f"label-{i}"
        prompt = f"Select repository {r.full_name} and load it for questions."
        components.append(_text(label, f"{r.full_name}  ·  {r.language or 'n/a'}  ·  ★{r.stars}"))
        components.append(_button(f"repo-{i}", label, "select_repo", prompt, "primary"))
    return {"id": sid, "kind": "picker", "a2ui": _surface(sid, components, {})}


def repo_overview(detail: RepoDetail, seq: int) -> dict:
    sid = f"overview-{seq}"
    components = [
        {"id": "root", "component": "Card", "child": "col"},
        {"id": "col", "component": "Column",
         "children": ["name", "desc", "meta"]},
        _text("name", {"path": "/full_name"}, "h3"),
        _text("desc", {"path": "/description"}, "body"),
        _text("meta", {"path": "/meta"}, "caption"),
    ]
    data = {
        "full_name": detail.full_name,
        "description": detail.description or "(no description)",
        "meta": f"{detail.language or 'n/a'} · ★{detail.stars} · {detail.default_branch}",
    }
    return {"id": sid, "kind": "overview", "a2ui": _surface(sid, components, data)}


def code_card(file: str, line_range: str, code: str, seq: int) -> dict:
    sid = f"code-{seq}"
    components = [
        {"id": "root", "component": "Card", "child": "col"},
        {"id": "col", "component": "Column", "children": ["hdr", "div", "code"]},
        _text("hdr", {"path": "/header"}, "caption"),
        {"id": "div", "component": "Divider"},
        _text("code", {"path": "/code"}, "body"),
    ]
    data = {"header": f"{file}:{line_range}", "code": code}
    return {"id": sid, "kind": "code", "a2ui": _surface(sid, components, data)}


def follow_up_chips(questions: Iterable[str], seq: int) -> dict:
    sid = f"chips-{seq}"
    questions = list(questions)
    components: list[dict] = [
        {"id": "root", "component": "Row",
         "children": [f"chip-{i}" for i in range(len(questions))]},
    ]
    for i, q in enumerate(questions):
        label = f"chiplabel-{i}"
        components.append(_text(label, q))
        components.append(_button(f"chip-{i}", label, "follow_up", q, "borderless"))
    return {"id": sid, "kind": "chips", "a2ui": _surface(sid, components, {})}


def error_surface(message: str, seq: int) -> dict:
    sid = f"error-{seq}"
    components = [
        {"id": "root", "component": "Card", "child": "col"},
        {"id": "col", "component": "Column", "children": ["title", "msg"]},
        _text("title", "Something went wrong", "h4"),
        _text("msg", {"path": "/message"}, "body"),
    ]
    return {"id": sid, "kind": "error", "a2ui": _surface(sid, components, {"message": message})}
