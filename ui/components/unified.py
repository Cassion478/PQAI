import streamlit as st
from ui.api_client import PQAIClient, APIClientError

def render_unified_tab(client: PQAIClient, session_id: str):
    st.header("✨ Ask PQAI (Unified)")
    st.markdown(
        "Ask a question across **both** the public scientific literature and your authorized personal collections."
    )

    collections = []
    if st.session_state.get("token"):
        try:
            collections = client.list_personal_collections()
        except APIClientError as e:
            if getattr(e, 'status_code', None) == 401:
                st.warning("Your session has expired. Please log in again to use personal collections.")
            else:
                st.error("Failed to load collections.")
    else:
        st.info("🔐 Log in via Personal Documents to include your own collections.")

    collection_opts = {"None (Scientific Only)": None}
    for c in collections:
        collection_opts[f"{c['name']}"] = c["id"]

    with st.form("unified_ask_form"):
        query = st.text_area(
            "Unified Research Question",
            placeholder="e.g. Compare the methodology in my uploaded paper with the scientific literature.",
            height=100
        )
        
        col_sel = st.selectbox("Personal Collection to Include", options=list(collection_opts.keys()))
        
        with st.expander("⚙️ Advanced Settings", expanded=False):
            top_k = st.slider("Top K Context Per Domain", min_value=1, max_value=20, value=5)
            
        submitted = st.form_submit_button("Ask Question", type="primary")

    if submitted:
        if not query.strip():
            st.warning("Please enter a non-empty query.")
            return

        with st.status("🧠 Routing query and retrieving evidence...", expanded=True) as status:
            try:
                selected_col_id = collection_opts[col_sel]
                response = client.unified_query(query=query.strip(), collection_id=selected_col_id, top_k=top_k)
                status.update(label="Answer generated", state="complete", expanded=False)
            except APIClientError as e:
                st.error(f"Unified Query Error: {e.detail}", icon="🚨")
                status.update(label="Generation failed", state="error", expanded=False)
                return

        route = response.get("route")
        
        # Route Banner
        if route == "scientific":
            st.info("🎯 **Route: Scientific Knowledge Only**")
        elif route == "personal":
            st.success("🎯 **Route: Personal Knowledge Only**")
        elif route == "mixed":
            st.warning("🎯 **Route: Mixed Domain Retrieval**")

        st.divider()

        answer = response.get("answer", "")
        sources = response.get("sources", [])
        validation = response.get("validation", {})

        st.markdown("<h3 style='color:#F8FAFC; margin-bottom:1rem; font-size:1.1rem;'>Answer</h3>", unsafe_allow_html=True)
        from ui.components.cards import render_answer
        render_answer(answer)
        
        if validation:
            v_status = validation.get("status")
            v_details = validation.get("details", "")
            if v_status == "SUPPORTED":
                st.success(f"**Validation:** {v_status} - {v_details}")
            elif v_status == "UNSUPPORTED":
                st.error(f"**Validation:** {v_status} - {v_details}")
            else:
                st.warning(f"**Validation:** {v_status} - {v_details}")

        st.markdown("<h4 style='color:#F8FAFC; margin-top:2rem; margin-bottom:1rem; font-size:1rem;'>Sources</h4>", unsafe_allow_html=True)
        
        sci_sources = [s for s in sources if s.get("domain") == "scientific"]
        pers_sources = [s for s in sources if s.get("domain") == "personal"]
        
        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**Scientific Sources**")
            if sci_sources:
                for idx, s in enumerate(sci_sources):
                    title = s.get("title", "Unknown Paper")
                    arxiv = s.get("arxiv_id", "")
                    with st.expander(f"[{idx+1}] {title[:60]}..."):
                        st.caption(f"ArXiv ID: {arxiv} | Chunk: {s.get('chunk_index')}")
            else:
                st.info("No scientific sources used.")
                
        with col2:
            st.markdown("**Personal Sources**")
            if pers_sources:
                for idx, s in enumerate(pers_sources):
                    fname = s.get("filename", "Unknown Document")
                    pages = s.get("page_numbers", [])
                    pages_str = ", ".join(map(str, pages)) if pages else "Unknown"
                    with st.expander(f"[{idx+1}] {fname}"):
                        st.caption(f"Pages: {pages_str} | Chunk: {s.get('chunk_index')}")
            else:
                st.info("No personal sources used.")
