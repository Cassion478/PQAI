import streamlit as st

def render_paper_card(item: dict, idx: int = None):
    """
    Renders a unified research paper card.
    Expects metadata fields from either SearchResultItem or SourceItem schemas.
    """
    chunk_id = item.get("chunk_id", "N/A")
    paper_id = item.get("paper_id", "N/A")
    content = item.get("content", "")
    title = item.get("title")
    arxiv_id = item.get("arxiv_id")
    
    with st.container(border=True):
        # Build Title String
        prefix = f"#{idx} " if idx is not None else ""
        if title:
            st.markdown(f"### {prefix} {title}")
        else:
            st.markdown(f"### {prefix} Paper `{paper_id}`")
            
        # Metadata / Relevance metrics
        meta_parts = []
        if arxiv_id:
            meta_parts.append(f"arXiv: `{arxiv_id}`")
        else:
            meta_parts.append(f"Paper ID: `{paper_id}`")
            
        meta_parts.append(f"Chunk ID: `{chunk_id}`")
        
        # Relevance Metrics (from search endpoints)
        if item.get("rerank_score") is not None:
            meta_parts.append(f"Rerank Score: `{item['rerank_score']:.4f}`")
        elif item.get("rrf_score") is not None:
            meta_parts.append(f"RRF Score: `{item['rrf_score']:.4f}`")
        elif item.get("similarity") is not None:
            meta_parts.append(f"Similarity: `{item['similarity']:.4f}`")
        elif item.get("fts_rank") is not None:
            meta_parts.append(f"FTS Rank: `{item['fts_rank']:.4f}`")
            
        if meta_parts:
            st.caption(" | ".join(meta_parts))
            
        # Abstract / Content
        if content:
            if len(content) > 500:
                st.markdown(content[:500] + "...")
                with st.expander("Read full excerpt"):
                    st.markdown(content)
            else:
                st.markdown(content)
    
def render_sources(sources: list):
    """
    Renders source citations inside a compact expander.
    """
    if not sources:
        return
        
    with st.expander("📚 Supporting Evidence (Sources)"):
        for idx, src in enumerate(sources, start=1):
            title = src.get('title', 'Paper Title')
            arxiv_id = src.get('arxiv_id', 'N/A')
            paper_id = src.get('paper_id', 'N/A')
            chunk_id = src.get('chunk_id', 'N/A')
            
            st.markdown(f"**[{idx}] {title}** (`arXiv:{arxiv_id}`)")
            st.caption(f"Paper ID: `{paper_id}` | Chunk ID: `{chunk_id}`")
