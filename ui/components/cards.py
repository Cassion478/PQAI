import streamlit as st

def render_paper_card(item: dict, idx: int = None):
    """
    Renders a unified research paper card.
    Expects metadata fields from either SearchResultItem or SourceItem schemas.
    """
    chunk_id = item.get("chunk_id", "N/A")
    paper_id = item.get("paper_id", "N/A")
    content = item.get("content", "")
    title = item.get("title", f"Paper {paper_id}")
    arxiv_id = item.get("arxiv_id")
    
    # Build Metadata line
    meta_parts = []
    if arxiv_id:
        meta_parts.append(f"arXiv:{arxiv_id}")
    
    # Identify relevant metrics
    metrics_html = ""
    if item.get("rerank_score") is not None:
        metrics_html += f"<span class='pqai-pill pqai-pill-purple'>Rerank: {item['rerank_score']:.3f}</span>"
    elif item.get("rrf_score") is not None:
        metrics_html += f"<span class='pqai-pill pqai-pill-purple'>RRF: {item['rrf_score']:.3f}</span>"
    elif item.get("similarity") is not None:
        metrics_html += f"<span class='pqai-pill pqai-pill-purple'>Similarity: {item['similarity']:.3f}</span>"
    elif item.get("fts_rank") is not None:
        metrics_html += f"<span class='pqai-pill pqai-pill-purple'>FTS Rank: {item['fts_rank']:.3f}</span>"
        
    metrics_html += f"<span class='pqai-pill'>Chunk {chunk_id}</span>"

    prefix = f"[{idx}] " if idx is not None else ""
    full_title = f"{prefix}{title}"
    
    abstract_html = f"<div class='pqai-paper-abstract'>{content[:450]}{'...' if len(content) > 450 else ''}</div>"
    
    st.markdown(
        f"""
        <div class="pqai-paper-card">
            <div class="pqai-paper-title">
                {full_title}
            </div>
            <div class="pqai-paper-meta">
                {" &middot; ".join(meta_parts) if meta_parts else "No metadata available"}
            </div>
            <div style="margin-bottom:0.7rem;">
                {metrics_html}
            </div>
            {abstract_html}
        </div>
        """,
        unsafe_allow_html=True,
    )
    
    # If the content was truncated, offer a standard expander outside the HTML block
    if len(content) > 450:
        with st.expander("Read full excerpt"):
            st.markdown(content)
    
def render_sources(sources: list):
    """
    Renders source citations with the premium research design.
    """
    if not sources:
        return
        
    st.markdown(f"<div style='margin-top: 1.5rem; margin-bottom: 0.5rem; color: #94A3B8; font-size: 0.85rem; text-transform: uppercase; letter-spacing: 0.05em; font-weight: 600;'>Sources &middot; {len(sources)} papers</div>", unsafe_allow_html=True)
    
    for idx, src in enumerate(sources, start=1):
        title = src.get('title', 'Paper Title')
        arxiv_id = src.get('arxiv_id', 'N/A')
        paper_id = src.get('paper_id', 'N/A')
        chunk_id = src.get('chunk_id', 'N/A')
        
        st.markdown(
            f"""
            <div class="pqai-paper-card" style="padding: 1rem; margin-bottom: 0.5rem;">
                <div class="pqai-paper-title" style="font-size: 0.95rem; margin-bottom: 0.3rem;">
                    [{idx}] {title}
                </div>
                <div class="pqai-paper-meta" style="margin-bottom: 0;">
                    Paper ID: {paper_id} &middot; arXiv: {arxiv_id} &middot; Chunk {chunk_id}
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )

def render_answer(answer: str):
    """
    Renders the RAG answer in a premium container.
    """
    st.markdown(
        f"""
        <div class="pqai-answer">
            {answer}
        </div>
        """,
        unsafe_allow_html=True
    )
