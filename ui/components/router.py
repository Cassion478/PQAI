import pandas as pd
import streamlit as st
from ui.api_client import PQAIClient, APIClientError

def render_router_tab(client: PQAIClient, session_id: str):
    """
    Renders the Unified Query Router interface. Automatically classifies queries
    to SQL, RAG, or Unsupported, or applies an explicit forced route override.
    """
    st.header("🎯 Unified Query Router")
    st.markdown(
        "Ask any question about the 197-paper research corpus. The router automatically identifies "
        "whether your request requires a statistical database query or a deep research synthesis."
    )

    with st.form("router_form"):
        query = st.text_input(
            "Enter your research query",
            placeholder="e.g. Which papers propose new evaluation benchmarks? OR How many papers were published in 2023?",
            key="router_query_input"
        )
        
        with st.expander("⚙️ Advanced Settings", expanded=False):
            col1, col2 = st.columns([3, 1])
            with col1:
                force_route_selection = st.selectbox(
                    "Route Mode Override",
                    options=["Auto (Recommended)", "sql", "rag", "unsupported"],
                    help="Select 'Auto' for automatic query intent classification, or force a specific pipeline route."
                )
            with col2:
                top_k = st.slider("Top K Context", min_value=1, max_value=20, value=5, help="Only used if RAG route is selected.")

        submitted = st.form_submit_button("Submit Query", type="primary")

    if submitted:
        if not query.strip():
            st.warning("Please enter a non-empty query.")
            return

        force_route = None if force_route_selection == "Auto (Recommended)" else force_route_selection

        with st.spinner("Classifying and routing query..."):
            try:
                response = client.route(query=query.strip(), top_k=top_k, session_id=session_id, force_route=force_route)
            except APIClientError as e:
                st.error(f"Router Error: {e.detail}")
                return

        route = response.get("route")
        exec_time = response.get("execution_time_ms", 0.0)

        # 1. Primary Route Result Banner (User Correction #2)
        if route == "sql":
            st.info("🎯 **Route: Database Metadata Query**")
        elif route == "rag":
            st.success("🎯 **Route: Research Answer**")
        elif route == "unsupported":
            st.warning("🎯 **Route: Unsupported Query**")
        else:
            st.info(f"🎯 **Route: {route}**")

        st.divider()

        # 2. Render Route Specific Output
        if route == "sql" and response.get("sql_response"):
            sql_resp = response["sql_response"]
            sql_str = sql_resp.get("generated_sql", "")
            rows = sql_resp.get("rows", [])
            cols = sql_resp.get("columns", [])

            # Read-only SQL view (User Correction #3)
            st.subheader("Generated SQL (read-only)")
            st.code(sql_str, language="sql")

            if rows and cols:
                df = pd.DataFrame(rows, columns=cols)
                st.subheader("Query Results")
                st.dataframe(df, use_container_width=True)
                st.caption(f"Returned {sql_resp.get('row_count', len(rows))} rows in {sql_resp.get('execution_time_ms', 0):.1f} ms")
            else:
                st.info("No database rows returned.")

        elif route == "rag" and response.get("rag_response"):
            rag_resp = response["rag_response"]
            answer = rag_resp.get("answer", "")
            sources = rag_resp.get("sources", [])

            st.subheader("Research Answer")
            st.markdown(answer)

            if sources:
                with st.expander("📚 Source Citations & References", expanded=False):
                    for idx, src in enumerate(sources, start=1):
                        st.markdown(f"**[{idx}] {src.get('title', 'Paper')}** (`arXiv:{src.get('arxiv_id', 'N/A')}`)")
                        st.caption(f"Paper ID: {src.get('paper_id')} | Chunk ID: {src.get('chunk_id')}")
                        st.divider()

        elif route == "unsupported":
            direct_ans = response.get("direct_response") or response.get("reasoning")
            st.subheader("System Guidance")
            st.markdown(direct_ans or "This query is out of scope for the PQAI research corpus.")

        # 3. Advanced Technical Details Expander (User Correction #2)
        with st.expander("⚙️ Advanced Details", expanded=False):
            st.json({
                "route": response.get("route"),
                "intent": response.get("intent"),
                "confidence": response.get("confidence"),
                "classification_source": response.get("classification_source"),
                "execution_time_ms": exec_time,
                "reasoning": response.get("reasoning")
            })
