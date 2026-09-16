import os
import sys
import streamlit as st

# Ensure the root project directory is in the Python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ui.api_client import PQAIClient
from ui.components.sidebar import render_sidebar
from ui.components.router import render_router_tab
from ui.components.search import render_search_tab
from ui.components.ask import render_ask_tab
from ui.components.chat import render_chat_tab
from ui.components.sql import render_sql_tab

def main():
    st.set_page_config(
        page_title="PQAI - Research Assistant",
        page_icon="🔬",
        layout="wide",
        initial_sidebar_state="expanded"
    )

    # Initialize Central API Client
    api_url = os.getenv("PQAI_API_URL", "http://localhost:8000")
    client = PQAIClient(base_url=api_url)

    # Render Sidebar and retrieve session context
    sidebar_context = render_sidebar(client)
    session_id = sidebar_context["session_id"]

    # Main Application Header
    st.title("🔬 PQAI Research Paper Assistant")
    st.markdown(
        "Interactive portal for exploring, searching, and questioning the **197-paper Physics & CS corpus**. "
        "Powered by hybrid vector retrieval, RAG, natural language SQL, and an intelligent query router."
    )

    # Main Navigation Tabs
    tab_router, tab_chat, tab_search, tab_ask, tab_sql = st.tabs([
        "🎯 Unified Router",
        "💬 Streaming Chat",
        "🔍 Paper Search",
        "❓ Ask Question (RAG)",
        "📊 Database Metadata (SQL)"
    ])

    with tab_router:
        render_router_tab(client, session_id=session_id)

    with tab_chat:
        render_chat_tab(client, session_id=session_id)

    with tab_search:
        render_search_tab(client)

    with tab_ask:
        render_ask_tab(client, session_id=session_id)

    with tab_sql:
        render_sql_tab(client)

if __name__ == "__main__":
    main()
