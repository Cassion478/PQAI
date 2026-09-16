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

        with st.spinner("Retrieving context & generating answer..."):
            try:
                response = client.ask(query=query.strip(), top_k=top_k, session_id=session_id)
            except APIClientError as e:
                st.error(f"RAG Error: {e.detail}")
                return

        answer = response.get("answer", "")
        sources = response.get("sources", [])

        st.subheader("Answer")
        st.markdown(answer)

        if sources:
            st.divider()
            st.subheader("Source Citations")
            for idx, src in enumerate(sources, start=1):
                with st.expander(f"[{idx}] {src.get('title', 'Paper Title')} (arXiv:{src.get('arxiv_id', 'N/A')})"):
                    st.write(f"**Paper ID:** `{src.get('paper_id')}`")
                    st.write(f"**Chunk ID:** `{src.get('chunk_id')}` (Index: {src.get('chunk_index')})")
