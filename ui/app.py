import os
import sys
import streamlit as st

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ui.theme import inject_pqai_theme
from ui.components.navigation import render_navigation
from ui.components.history import render_chat_history
from ui.api_client import PQAIClient
from ui.components.sidebar import render_sidebar
from ui.components.router import render_router_tab
from ui.components.search import render_search_tab
from ui.components.ask import render_ask_tab
from ui.components.chat import render_chat_tab
from ui.components.sql import render_sql_tab
from ui.components.personal import render_personal_tab
from ui.components.unified import render_unified_tab

def main():
    st.set_page_config(
        page_title="PQAI - Research Assistant",
        page_icon="🔬",
        layout="wide",
        initial_sidebar_state="expanded"
    )
    
    # Apply global theme
    inject_pqai_theme()

    # Initialize Central API Client
    api_url = os.getenv("PQAI_API_URL", "http://localhost:8000")
    token = st.session_state.get("token")
    client = PQAIClient(base_url=api_url, token=token)

    # Render Sidebar Navigation
    page = render_navigation()
    
    # Render History (if on chat) or standard context sidebar
    st.sidebar.divider()
    if page == "chat":
        render_chat_history()
    else:
        render_sidebar(client)

    # Note: We still pass session_id to components that need it, 
    # taking it from history state for chat, or a basic default
    if "active_session_id" in st.session_state:
        session_id = st.session_state.active_session_id
    else:
        session_id = "default-session"

    # Route to selected page
    if page == "search":
        render_search_tab(client)
    elif page == "chat":
        render_chat_tab(client, session_id=session_id)
    elif page == "ask":
        render_ask_tab(client, session_id=session_id)
    elif page == "sql":
        render_sql_tab(client)
    elif page == "router":
        render_router_tab(client, session_id=session_id)
    elif page == "personal":
        render_personal_tab(client)
    elif page == "unified":
        render_unified_tab(client, session_id=session_id)

if __name__ == "__main__":
    main()
