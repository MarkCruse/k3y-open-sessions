"""Bidirectional Streamlit component for the K3Y grid and session list."""

from pathlib import Path

import streamlit as st


ASSET_DIR = Path(__file__).with_name("k3y_grid_component")


def _read(name):
    return ASSET_DIR.joinpath(name).read_text(encoding="utf-8")


_component = st.components.v2.component(
    "k3y_session_grid",
    html=_read("component.html"),
    css=_read("component.css"),
    js=_read("component.js"),
)

def session_grid(*, data, selections, key):
    """Render the grid and return selections grouped by K3Y area."""
    def remember():
        state = st.session_state.get(key)
        value = state.get("selections") if isinstance(state, dict) else getattr(state, "selections", None)
        if value is not None:
            st.session_state[f"saved-{key}"] = value

    return _component(
        key=key,
        data={**data, "selections": selections},
        default={"selections": selections},
        on_selections_change=remember,
        on_clock_change=lambda: None,
        width="stretch",
        height="content",
    )
