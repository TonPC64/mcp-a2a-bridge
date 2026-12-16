"""Let an A2A agent refuse work when the shared registry marks it disabled."""

from __future__ import annotations

from mcp_a2a_bridge.config import load_registry, resolve_config_path


def disabled_reason(name: str) -> str | None:
    """Return a refusal message if the registry disables ``name``, else None.

    Fails open: a missing or broken registry must never take an agent down.
    """
    try:
        entry = load_registry(resolve_config_path()).agents.get(name)
    except Exception:
        return None
    if entry is not None and not entry.enabled:
        return f'Agent "{name}" is disabled. Enable it on the dashboard.'
    return None
