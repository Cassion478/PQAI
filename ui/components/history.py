import streamlit as st
import uuid

def initialize_history():
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []
    
    # We maintain active_session_id so chat.py knows which history to load/append to
    if "active_session_id" not in st.session_state:
        st.session_state.active_session_id = str(uuid.uuid4())
        
    if "chat_messages" not in st.session_state:
        st.session_state.chat_messages = []

def save_to_history(query: str, answer: str, sources: list = None):
    """
    Called when a new exchange happens. Updates the chat_messages and 
    synchronizes with the chat_history block for the active session.
    """
    # 1. Update current active chat messages
    # (assuming this is called after they've been appended to chat_messages natively, 
    #  or we can just sync the whole list)
    
    # 2. Sync to chat_history
    session_id = st.session_state.active_session_id
    
    # Find existing session in history or create new
    existing_session = next((s for s in st.session_state.chat_history if s["id"] == session_id), None)
    
    if existing_session:
        existing_session["messages"] = list(st.session_state.chat_messages)
    else:
        st.session_state.chat_history.insert(0, {
            "id": session_id,
            "title": query[:35] + "..." if len(query) > 35 else query,
            "messages": list(st.session_state.chat_messages)
        })

def render_chat_history():
    initialize_history()
    
    st.sidebar.markdown(
        '<div class="pqai-history-label">Recent Sessions</div>',
        unsafe_allow_html=True,
    )

    if not st.session_state.chat_history:
        st.sidebar.caption("No recent sessions")

    for index, session in enumerate(st.session_state.chat_history[:8]):
        # Highlight active session or just standard button
        is_active = session["id"] == st.session_state.active_session_id
        label = f"▸ {session['title']}" if is_active else session['title']
        
        if st.sidebar.button(
            label,
            key=f"history_{session['id']}",
            use_container_width=True,
        ):
            st.session_state.active_session_id = session["id"]
            st.session_state.chat_messages = list(session["messages"])
            st.rerun()

    if st.session_state.chat_history:
        if st.sidebar.button(
            "Clear history",
            key="clear_history",
            use_container_width=True,
        ):
            st.session_state.chat_history = []
            st.session_state.active_session_id = str(uuid.uuid4())
            st.session_state.chat_messages = []
            st.rerun()
            
def start_new_chat():
    st.session_state.active_session_id = str(uuid.uuid4())
    st.session_state.chat_messages = []
