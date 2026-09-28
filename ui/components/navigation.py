import streamlit as st

PAGES = {
    "✨  Ask PQAI (Unified)": "unified",
    "⌕  Research Search": "search",
    "◉  Research Chat": "chat",
    "✦  Ask PQAI (Scientific)": "ask",
    "⌘  SQL Explorer": "sql",
    "🎯 Route Explorer": "router",
    "📁 Personal Documents": "personal"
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

    return PAGES[selected_label]
