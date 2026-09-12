import psycopg
from typing import List, Tuple, Dict, Any
from api.schemas import SearchResultItem, SourceItem

class ContextBuilder:
    def __init__(self, conn: psycopg.Connection):
        self.conn = conn

    def build(self, results: List[SearchResultItem], token_budget: int = 15000) -> Tuple[str, List[SourceItem]]:
        """
        Takes retrieved chunks, fetches metadata from the DB, prevents duplicates,
        and builds the string context to pass to the LLM.
        """
        if not results:
            return "No context available.", []

        # Dedup by chunk_id
        seen_chunks = set()
        unique_results = []
        for r in results:
            if r.chunk_id not in seen_chunks:
                unique_results.append(r)
                seen_chunks.add(r.chunk_id)

        # Collect paper IDs to fetch metadata
        paper_ids = list({r.paper_id for r in unique_results})
        
        # Fetch metadata
        metadata_map = {}
        if paper_ids:
            with self.conn.cursor() as cur:
                # Get paper arxiv_id, title and chunk indexes
                # We need chunk_index to display it
                cur.execute("""
                    SELECT c.id, c.chunk_index, p.arxiv_id, p.title 
                    FROM chunks c
                    JOIN papers p ON c.paper_id = p.id
                    WHERE p.id = ANY(%s)
                """, (paper_ids,))
                
                for row in cur.fetchall():
                    chunk_id, chunk_index, arxiv_id, title = row
                    metadata_map[str(chunk_id)] = {
                        "chunk_index": chunk_index,
                        "arxiv_id": arxiv_id,
                        "title": title
                    }

        context_parts = []
        sources = []
        current_length = 0

        for r in unique_results:
            meta = metadata_map.get(str(r.chunk_id))
            if not meta:
                continue

            # Very rough token approximation: 1 word ~ 1.3 tokens. 
            # Or just use char count budget (e.g. 1 token ~ 4 chars).
            # We'll use char count for simplicity budget.
            chunk_text = f"--- Source ---\nTitle: {meta['title']} (arXiv: {meta['arxiv_id']})\nContent:\n{r.content}\n\n"
            
            if current_length + len(chunk_text) > token_budget * 4:
                break # Reached budget
            
            context_parts.append(chunk_text)
            current_length += len(chunk_text)
            
            sources.append(
                SourceItem(
                    paper_id=r.paper_id,
                    arxiv_id=meta["arxiv_id"],
                    title=meta["title"],
                    chunk_id=str(r.chunk_id),
                    chunk_index=meta["chunk_index"]
                )
            )

        final_context = "".join(context_parts)
        if not final_context:
            final_context = "No context available."

        return final_context, sources
