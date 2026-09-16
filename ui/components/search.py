import streamlit as st
from ui.api_client import PQAIClient, APIClientError

def render_search_tab(client: PQAIClient):
    """
    Renders the Paper Search and Retrieval interface. Supports Vector,
    Keyword (FTS), and Hybrid search with optional Cross-Encoder reranking.
    """
    st.header("🔍 Paper Search & Retrieval")
    st.markdown("Search through the 197-paper corpus using vector embeddings, full-text keyword search, or hybrid RRF retrieval.")

    with st.form("search_form"):
        query = st.text_input(
            "Search Query",
            placeholder="e.g. quantum error correction codes",
            key="search_query_input"
        )

        with st.expander("⚙️ Advanced Settings"):
            col1, col2, col3 = st.columns([2, 2, 2])
            with col1:
                mode = st.selectbox("Retrieval Mode", options=["hybrid", "vector", "keyword"])
            with col2:
                top_k = st.slider("Top K Results", min_value=1, max_value=50, value=10)
            with col3:
                rerank = st.checkbox("Enable Reranking", value=False, help="Applies Cross-Encoder reranking to hybrid candidates.")

        submitted = st.form_submit_button("Search Papers", type="primary")

    if submitted:
        if not query.strip():
            st.warning("Please enter a search query.")
            return

        with st.spinner("Searching corpus..."):
            try:
                response = client.search(query=query.strip(), mode=mode, top_k=top_k, rerank=rerank)
            except APIClientError as e:
                st.error(f"Search Error: {e.detail}")
                return

        results = response.get("results", [])
        result_count = response.get("result_count", len(results))

        st.subheader(f"Retrieved Results ({result_count})")
        if not results:
            st.info("No matching chunks found.")
            return

        for idx, item in enumerate(results, start=1):
            chunk_id = item.get("chunk_id", "N/A")
            paper_id = item.get("paper_id", "N/A")
            content = item.get("content", "")

            with st.container():
                st.markdown(f"### #{idx} Paper `{paper_id}` — Chunk `{chunk_id}`")
                
                # Metrics pill line
                metrics = []
                if item.get("rerank_score") is not None:
                    metrics.append(f"Rerank Score: `{item['rerank_score']:.4f}`")
                if item.get("rrf_score") is not None:
                    metrics.append(f"RRF Score: `{item['rrf_score']:.4f}`")
                if item.get("similarity") is not None:
                    metrics.append(f"Similarity: `{item['similarity']:.4f}`")
                if item.get("fts_rank") is not None:
                    metrics.append(f"FTS Rank: `{item['fts_rank']:.4f}`")
                
                if metrics:
                    st.caption(" | ".join(metrics))

                st.markdown(content)
                st.divider()
