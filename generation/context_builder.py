import psycopg
import tiktoken
from typing import List, Tuple, Dict, Any
from api.schemas import SearchResultItem, SourceItem

class ContextBuilder:
    def __init__(self, conn: psycopg.Connection):
        self.conn = conn
        self.encoding = tiktoken.get_encoding("cl100k_base")

    def build(self, results: List[SearchResultItem], token_budget: int = 15000) -> Tuple[str, List[SourceItem]]:
        """
        Takes retrieved chunks, fetches metadata from the DB, prevents duplicates,
        and builds the string context to pass to the LLM using exact token counting.
        """
        from utils.telemetry import get_tracer_span

        with get_tracer_span("context_builder.build") as span:
            span.set_attribute("pqai.context.input_chunks", len(results))

            if not results:
                span.set_attribute("pqai.context.output_chunks", 0)
                span.set_attribute("pqai.context.tokens", 0)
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
        paper_source_map = {}  # paper_id -> source_number
        current_tokens = 0

        # Reserve some tokens for the LLM system prompt / question instructions
        effective_budget = max(0, token_budget - 500)

        for r in unique_results:
            meta = metadata_map.get(str(r.chunk_id))
            if not meta:
                continue

            paper_key = str(r.paper_id)
            is_new_paper = paper_key not in paper_source_map
            source_number = paper_source_map[paper_key] if not is_new_paper else (len(paper_source_map) + 1)

            chunk_text = f"--- Source [{source_number}] ---\nTitle: {meta['title']} (arXiv: {meta['arxiv_id']})\nContent:\n{r.content}\n\n"
            chunk_tokens = len(self.encoding.encode(chunk_text))

            if current_tokens + chunk_tokens > effective_budget:
                break # Reached token budget, deterministically truncate remaining lower-priority chunks

            if is_new_paper:
                paper_source_map[paper_key] = source_number
                sources.append(
                    SourceItem(
                        paper_id=r.paper_id,
                        arxiv_id=meta["arxiv_id"],
                        title=meta["title"],
                        chunk_id=str(r.chunk_id),
                        chunk_index=meta["chunk_index"]
                    )
                )

            context_parts.append(chunk_text)
            current_tokens += chunk_tokens

        final_context = "".join(context_parts)
        if not final_context:
            final_context = "No context available."

        span.set_attribute("pqai.context.output_chunks", len(sources))
        span.set_attribute("pqai.context.tokens", current_tokens)

        return final_context, sources
