import streamlit as st

PAGES = {
    "🔬 Scientific Search": "search",
    "💬 Scientific Chat": "chat",
    "🤖 Scientific RAG": "ask",
    "📁 Personal Documents": "personal",
    "✨ Ask PQAI (Unified)": "unified",
    "🗃️ SQL Explorer": "sql",
    "🗺️ Route Explorer": "router"
}

def render_navigation():
    st.sidebar.markdown(
        """
        <div style="
            font-size:1.45rem;
            font-weight:700;
            color:#F8FAFC;
            margin-bottom:0.2rem;
        ">
            PQAI
        </div>

        <div style="
            color:#64748B;
            font-size:0.78rem;
            margin-bottom:1.4rem;
        ">
            Research Intelligence
        </div>
        """,
        unsafe_allow_html=True,
    )

    selected_label = st.sidebar.radio(
        "Navigation",
        list(PAGES.keys()),
        label_visibility="collapsed",
    )

    if st.session_state.get("token"):
        st.sidebar.divider()
        if st.sidebar.button("Logout", use_container_width=True):
            st.session_state.token = None
            st.session_state.personal_collections = []
            st.session_state.active_collection_id = None
            st.session_state.personal_chat_history = {}
            st.rerun()

    return PAGES[selected_label]
