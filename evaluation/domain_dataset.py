import json
import os
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

@dataclass
class DomainEvalQuery:
    query_id: str
    query_text: str
    relevant_chunk_ids: List[str]
    category: Optional[str] = None
    difficulty: Optional[str] = None

class DomainDatasetLoader:
    def __init__(self, file_path: str):
        self.file_path = file_path

    def load(self) -> List[DomainEvalQuery]:
        if not os.path.exists(self.file_path):
            raise FileNotFoundError(f"Domain dataset not found: {self.file_path}")

        with open(self.file_path, "r", encoding="utf-8") as f:
            try:
                data = json.load(f)
            except json.JSONDecodeError as e:
                raise ValueError(f"Malformed JSON in domain dataset: {e}")

        if not isinstance(data, list):
            raise ValueError("Dataset must be a JSON list of query objects.")
            
        if not data:
            raise ValueError("Domain dataset cannot be empty.")

        queries = []
        seen_query_ids = set()

        for idx, item in enumerate(data):
            if not isinstance(item, dict):
                raise ValueError(f"Item at index {idx} must be a JSON object.")

            query_id = item.get("query_id")
            query_text = item.get("query_text")
            relevant_chunk_ids = item.get("relevant_chunk_ids")

            if not query_id or not isinstance(query_id, str):
                raise ValueError(f"Missing or invalid 'query_id' at index {idx}.")
            if query_id in seen_query_ids:
                raise ValueError(f"Duplicate query_id found: {query_id}")
            seen_query_ids.add(query_id)

            if not query_text or not isinstance(query_text, str) or not query_text.strip():
                raise ValueError(f"Missing or empty 'query_text' for query_id '{query_id}'.")

            if not relevant_chunk_ids or not isinstance(relevant_chunk_ids, list):
                raise ValueError(f"Missing or invalid 'relevant_chunk_ids' for query_id '{query_id}'. Must be a list.")
            
            seen_chunks = set()
            for chunk_id in relevant_chunk_ids:
                if not isinstance(chunk_id, str):
                    raise ValueError(f"Invalid chunk_id format in relevant_chunk_ids for query '{query_id}'. Must be strings.")
                if chunk_id in seen_chunks:
                    raise ValueError(f"Duplicate relevant chunk_id '{chunk_id}' for query '{query_id}'.")
                seen_chunks.add(chunk_id)

            category = item.get("category")
            difficulty = item.get("difficulty")

            queries.append(DomainEvalQuery(
                query_id=query_id,
                query_text=query_text.strip(),
                relevant_chunk_ids=relevant_chunk_ids,
                category=category,
                difficulty=difficulty
            ))

        return queries

def validate_against_db(queries: List[DomainEvalQuery], conn) -> None:
    """
    Validates that all referenced relevant_chunk_ids actually exist in the database.
    This separation keeps the core loader independent of the DB where possible.
    """
    with conn.cursor() as cur:
        for q in queries:
            for chunk_id in q.relevant_chunk_ids:
                cur.execute("SELECT 1 FROM chunks WHERE id = %s", (chunk_id,))
                if not cur.fetchone():
                    raise ValueError(f"Chunk ID '{chunk_id}' referenced in query '{q.query_id}' does not exist in the database.")
