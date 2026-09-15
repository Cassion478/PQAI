import uuid
import streamlit as st
from typing import Dict, Any
from ui.api_client import PQAIClient, APIClientError

def render_sidebar(client: PQAIClient) -> Dict[str, Any]:
    """
    Renders the sidebar with system health status, API URL info,
    and multi-turn session ID controls.
    """
    st.sidebar.title("🔬 PQAI Assistant")
    st.sidebar.caption("Physics & Computer Science Paper QA")
    st.sidebar.divider()

    # Session State Initialization
    if "session_id" not in st.session_state:
        st.session_state.session_id = f"session_{uuid.uuid4().hex[:8]}"

    # Backend Connection Status Check (on page load / rerun)
    st.sidebar.subheader("System Status")
    
    if "health_cache" not in st.session_state or st.sidebar.button("🔄 Refresh Status", key="refresh_status_btn"):
        try:
            health = client.get_health()
            ready = client.get_ready()
            st.session_state.health_cache = {"health": health, "ready": ready, "error": None}
        except APIClientError as e:
            st.session_state.health_cache = {"health": None, "ready": None, "error": str(e)}

    status_data = st.session_state.get("health_cache", {})
    if status_data.get("error"):
        st.sidebar.error(f"🔴 Offline\n\n{status_data['error']}")
        is_ready = False
    else:
        ready_obj = status_data.get("ready", {})
        if ready_obj.get("status") == "ready":
            st.sidebar.success("🟢 System Operational")
            is_ready = True
        else:
            checks = ready_obj.get("checks", {})
            st.sidebar.warning(f"🟡 Service Degraded\n\nDB: {checks.get('database')}, LLM: {checks.get('llm')}")
            is_ready = False

    st.sidebar.divider()

    # Session Management
    st.sidebar.subheader("Conversation Session")
    session_id = st.sidebar.text_input("Active Session ID", value=st.session_state.session_id)
    if session_id != st.session_state.session_id:
        st.session_state.session_id = session_id

    if st.sidebar.button("🆕 New Conversation"):
        st.session_state.session_id = f"session_{uuid.uuid4().hex[:8]}"
        if "chat_messages" in st.session_state:
            st.session_state.chat_messages = []
        st.rerun()

    st.sidebar.divider()

    # API Configuration Info
    st.sidebar.subheader("Configuration")
    st.sidebar.code(f"API: {client.base_url}", language="text")

    return {
        "session_id": st.session_state.session_id,
        "is_ready": is_ready
    }
