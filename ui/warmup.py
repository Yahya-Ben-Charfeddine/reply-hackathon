"""Load the agents' big libraries (anthropic, langgraph: about 10 s) in the background.

Every page starts it through apply_style(), so the agents are usually ready when the user opens Scenario.
"""

import importlib
import logging
import threading

import streamlit as st


def _load() -> None:
    try:
        importlib.import_module("agents.trigger")  # brings anthropic and langgraph with it
    except Exception:
        # Not fatal here: the Scenario page imports the agents itself and shows the real error
        logging.exception("The agents could not be loaded in the background")


@st.cache_resource(show_spinner=False)
def start_loading_agents() -> threading.Thread:
    """Runs once per app start, for all users and pages together."""
    thread = threading.Thread(target=_load, name="load-agents", daemon=True)
    thread.start()
    return thread


def wait_for_agents() -> None:
    """Returns at once when the agents are ready, otherwise when the loading is done."""
    start_loading_agents().join()
