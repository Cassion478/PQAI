import logging
import time
from typing import List, Tuple
from psycopg_pool import ConnectionPool

from ingestion.arxiv_fetcher import ArxivFetcher
from ingestion.parser import TextNormalizer
from ingestion.chunker import Chunker
from ingestion.embedding import EmbeddingService
from ingestion.repository import IngestionRepository
from ingestion.models import ArxivPaper

logger = logging.getLogger("ingestion_pipeline")

class IngestionPipeline:
    def __init__(self, pool: ConnectionPool, embedding_service: EmbeddingService = None):
        self.pool = pool
        self.fetcher = ArxivFetcher()
        self.normalizer = TextNormalizer()
        self.chunker = Chunker()
        self.embedding_service = embedding_service or EmbeddingService()
        self.meta = self.embedding_service.get_metadata()

    def _process_paper(self, paper: ArxivPaper) -> Tuple[bool, bool, int, float]:
        """
        Processes a single paper.
        Returns: (success, is_duplicate, num_chunks, processing_time)
        """
        start_time = time.time()
        
        # Check if duplicate BEFORE expensive normalization, chunking, and embedding
        with self.pool.connection() as conn:
            repo = IngestionRepository(conn)
            if repo.arxiv_id_exists(paper.arxiv_id):
                return True, True, 0, time.time() - start_time
        
        paper.title = self.normalizer.normalize(paper.title)
        paper.abstract = self.normalizer.normalize(paper.abstract)
        content = paper.content
        
        chunks = self.chunker.chunk_text(content)
        if not chunks:
            logger.warning(f"Paper {paper.arxiv_id} produced no chunks. Skipping.")
            return False, False, 0, time.time() - start_time
            
        try:
            embeddings = self.embedding_service.embed_batch(chunks)
        except Exception as e:
            logger.error(f"Failed to generate embeddings for {paper.arxiv_id}: {e}")
            return False, False, 0, time.time() - start_time

        with self.pool.connection() as conn:
            with conn.transaction():
                repo = IngestionRepository(conn)
                paper_id = repo.insert_paper(paper)
                
                if paper_id is None:
                    # Should be unreachable given the early check, but safe to keep
                    return True, True, 0, time.time() - start_time
                    
                repo.insert_chunks(
                    paper_id=paper_id,
                    chunks=chunks,
                    chunking_strategy=self.chunker.strategy_name,
                    embeddings=embeddings,
                    embedding_model=self.meta['embedding_model'],
                    model_version=self.meta['model_version'],
                    dimensions=self.meta['dimensions']
                )
                
        return True, False, len(chunks), time.time() - start_time

    def run(self, query: str, max_results: int = 5) -> dict:
        logger.info(f"Starting ingestion run: query='{query}', max_results={max_results}")
        
        fetch_start = time.time()
        try:
            papers = self.fetcher.fetch(query=query, max_results=max_results)
        except Exception as e:
            logger.error(f"Fetch failed: {e}")
            return {"status": "failed", "error": str(e)}
            
        fetch_time = time.time() - fetch_start
        logger.info(f"Fetched {len(papers)} papers from arXiv in {fetch_time:.2f}s.")

        inserted = 0
        skipped = 0
        failed = 0
        total_chunks = 0
        total_processing_time = 0.0

        for paper in papers:
            try:
                success, is_dup, chunks, p_time = self._process_paper(paper)
                total_processing_time += p_time
                if success:
                    if is_dup:
                        skipped += 1
                    else:
                        inserted += 1
                        total_chunks += chunks
                        logger.info(f"Ingested paper {paper.arxiv_id} with {chunks} chunks in {p_time:.2f}s")
                else:
                    failed += 1
            except Exception as e:
                logger.error(f"Failed to ingest paper {paper.arxiv_id}: {e}")
                failed += 1
                
        return {
            "status": "success",
            "requested": max_results,
            "fetched": len(papers),
            "inserted": inserted,
            "skipped": skipped,
            "failed": failed,
            "chunks_generated": total_chunks,
            "timing": {
                "fetch_time_s": fetch_time,
                "process_time_s": total_processing_time,
                "total_time_s": fetch_time + total_processing_time
            }
        }
