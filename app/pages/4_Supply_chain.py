import sys
from pathlib import Path

import streamlit as st

# Let this page import from the project root (data/, tools/, ui/)
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ui.style import apply_style  # noqa: E402

apply_style("Supply chain")  # must be the first Streamlit call

st.title("Supply chain")
