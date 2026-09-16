import streamlit as st
from ui.api_client import PQAIClient, APIClientError

def render_ask_tab(client: PQAIClient, session_id: str):
    """
    Renders the Synchronous RAG Question Answering interface.
    """
    st.header("❓ Question Answering (RAG)")
    st.markdown("Ask natural language questions to synthesize answers directly from retrieved research context.")

    with st.form("ask_form"):
        query = st.text_area(
            "Research Question",
            placeholder="e.g. What are the key limitations of baseline vision transformers?",
            key="ask_query_input",
            height=100
        )
        
        with st.expander("⚙️ Advanced Settings", expanded=False):
            top_k = st.slider("Context Chunks Top K", min_value=1, max_value=20, value=5)
            
        submitted = st.form_submit_button("Ask Question", type="primary")

    if submitted:
        if not query.strip():
            st.warning("Please enter a non-empty question.")
            return

        with st.status("🧠 Retrieving context & generating answer...", expanded=True) as status:
            try:
                response = client.ask(query=query.strip(), top_k=top_k, session_id=session_id)
                status.update(label="Answer generated", state="complete", expanded=False)
            except APIClientError as e:
                st.error(f"RAG Error: {e.detail}", icon="🚨")
                status.update(label="Generation failed", state="error", expanded=False)
                return

        answer = response.get("answer", "")
        sources = response.get("sources", [])

        st.markdown("<h3 style='color:#F8FAFC; margin-bottom:1rem; font-size:1.1rem;'>Answer</h3>", unsafe_allow_html=True)
        
        from ui.components.cards import render_sources, render_answer
        render_answer(answer)
        render_sources(sources)
