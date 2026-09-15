import streamlit as st
from ui.api_client import PQAIClient, APIClientError

def render_chat_tab(client: PQAIClient, session_id: str):
    """
    Renders the Streaming Conversational Chat interface using SSE.
    """
    st.header("💬 Conversational Research Chat")
    st.caption(f"Multi-turn conversation active under Session ID: `{session_id}`")

    # Initialize chat history state
    if "chat_messages" not in st.session_state:
        st.session_state.chat_messages = []

    # Display existing chat history
    for msg in st.session_state.chat_messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("sources"):
                with st.expander("📚 Citations", expanded=False):
                    for idx, src in enumerate(msg["sources"], start=1):
                        st.markdown(f"**[{idx}] {src.get('title', 'Paper')}** (`arXiv:{src.get('arxiv_id', 'N/A')}`)")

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
                        st.error(f"Streaming Error: {err_msg}")
                        break

                message_placeholder.markdown(full_response)

                if sources:
                    with st.expander("📚 Citations", expanded=False):
                        for idx, src in enumerate(sources, start=1):
                            st.markdown(f"**[{idx}] {src.get('title', 'Paper')}** (`arXiv:{src.get('arxiv_id', 'N/A')}`)")

                # Save assistant message to session state
                st.session_state.chat_messages.append({
                    "role": "assistant",
                    "content": full_response,
                    "sources": sources
                })

            except APIClientError as e:
                st.error(f"Chat Connection Error: {e.detail}")
