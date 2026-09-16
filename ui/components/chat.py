import streamlit as st
from ui.api_client import PQAIClient, APIClientError
from ui.components.cards import render_sources

def render_chat_tab(client: PQAIClient, session_id: str):
    """
    Renders the Streaming Conversational Chat interface using SSE.
    """
    col1, col2 = st.columns([4, 1])
    with col1:
        st.header("💬 Conversational Research Chat")
        st.caption(f"Multi-turn conversation active under Session ID: `{session_id}`")
    with col2:
        if st.button("🗑️ Clear Chat", use_container_width=True):
            st.session_state.chat_messages = []
            st.rerun()

    # Initialize chat history state
    if "chat_messages" not in st.session_state:
        st.session_state.chat_messages = []

    # Display existing chat history
    for msg in st.session_state.chat_messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            render_sources(msg.get("sources", []))

    # Chat Input
    prompt = st.chat_input("Ask a follow-up question...")

    if prompt:
        # 1. Append and render User Message
        st.session_state.chat_messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        # 2. Render Assistant Message with live SSE Streaming
        with st.chat_message("assistant"):
            message_placeholder = st.empty()
            full_response = ""
            sources = []

            with st.status("🧠 Generating response...", expanded=True) as status:
                try:
                    for event in client.stream_chat(query=prompt, session_id=session_id):
                        event_type = event.get("event")
                        event_data = event.get("data")
    
                        if event_type == "token":
                            full_response += str(event_data)
                            message_placeholder.markdown(full_response + "▌")
                        elif event_type == "sources" and isinstance(event_data, list):
                            sources = event_data
                        elif event_type == "error":
                            err_msg = event_data.get("error") if isinstance(event_data, dict) else str(event_data)
                            st.error(f"Streaming Error: {err_msg}", icon="🚨")
                            status.update(label="Response interrupted due to error", state="error", expanded=False)
                            break
                            
                    status.update(label="Response complete", state="complete", expanded=False)
                except APIClientError as e:
                    st.error(f"Chat Connection Error: {e.detail}", icon="🔌")
                    status.update(label="Connection failed", state="error", expanded=False)

            message_placeholder.markdown(full_response)
            render_sources(sources)

            # Save assistant message to session state
            st.session_state.chat_messages.append({
                "role": "assistant",
                "content": full_response,
                "sources": sources
            })
