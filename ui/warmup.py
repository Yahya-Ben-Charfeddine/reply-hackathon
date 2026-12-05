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


def _connect_sap() -> None:
    try:
        importlib.import_module("sap_mock.client").get_client()  # looks for the SAP server: about 4 s if there is none
    except Exception:
        logging.exception("SAP could not be reached in the background")  # the Approve button tries again


@st.cache_resource(show_spinner=False)
def start_loading_agents() -> threading.Thread:
    """Runs once per app start, for all users and pages together."""
    thread = threading.Thread(target=_load, name="load-agents", daemon=True)
    thread.start()
    threading.Thread(target=_connect_sap, name="connect-sap", daemon=True).start()  # nobody waits for this one
    return thread


def wait_for_agents() -> None:
    """Returns at once when the agents are ready, otherwise when the loading is done."""
    start_loading_agents().join()
