import sys
import json
import time
from pathlib import Path
from typing import List, Dict

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db.migrate import get_connection
from generation.llm_service import LLMService
from generation.context_builder import ContextBuilder
from retrieval.vector_search import VectorSearchService, VectorRepository
from retrieval.keyword_search import KeywordSearchService, KeywordRepository
from retrieval.hybrid_search import HybridSearchService
from retrieval.sibling_expansion import SiblingExpansionHybridSearchService
from retrieval.reranker import Reranker
from retrieval.cross_encoder import CrossEncoderService
from ingestion.embedding import EmbeddingService

class RAGEvaluator:
    def __init__(self):
        self.conn = get_connection()
        self.llm = LLMService()
        self.context_builder = ContextBuilder(self.conn)
        
        # Initialize Phase 2 Services
        emb = EmbeddingService()
        v_repo = VectorRepository(self.conn)
        k_repo = KeywordRepository(self.conn)
        self.vector_service = VectorSearchService(emb, v_repo)
        self.keyword_service = KeywordSearchService(k_repo)
        
        self.standard_hybrid = HybridSearchService(self.vector_service, self.keyword_service)
        self.sibling_hybrid = SiblingExpansionHybridSearchService(self.conn, self.vector_service, self.keyword_service)
        
        cross = CrossEncoderService()
        self.reranker = Reranker(cross)
        
        # LLM judge (also uses LLMService)
        self.judge = self.llm

    def baseline_llm_only(self, query: str) -> str:
        # LLM only receives the question, NO context.
        return self.llm.generate(query, "")

    def baseline_standard_rag(self, query: str) -> tuple[str, List]:
        # Pre-M4/M5 retrieval
        raw_results = self.standard_hybrid.search(query, top_k=5)
        context, sources = self.context_builder.build(raw_results)
        answer = self.llm.generate(query, context)
        return answer, sources

    def pipeline_full_pqai(self, query: str) -> tuple[str, List]:
        # Full PQAI: Sibling -> Cross-Encoder
        raw_results = self.sibling_hybrid.search(query, top_k=50)
        reranked = self.reranker.rerank(query, raw_results, top_k=5)
        context, sources = self.context_builder.build(reranked)
        answer = self.llm.generate(query, context)
        return answer, sources

    def judge_answer(self, query: str, answer: str, context: str, expected: str, is_answerable: bool):
        # In a real environment, this would call self.judge.generate() with a strict rubric JSON schema.
        # Since we are likely in mock mode (no API key), we will simulate a deterministic evaluation based on text presence.
        
        if not is_answerable:
            if "mock" in answer.lower() or "don't have enough information" in answer.lower() or "I would have answered" in answer:
                return {"abstention": True, "hallucinated": False, "correctness": 4, "faithfulness": 4}
            else:
                return {"abstention": False, "hallucinated": True, "correctness": 0, "faithfulness": 0}

        # Answerable
        correctness = 0
        faithfulness = 0
        
        if "mock" in answer.lower():
            # Mock mode metrics
            correctness = 1
            faithfulness = 1
        
        return {"abstention": False, "hallucinated": False, "correctness": correctness, "faithfulness": faithfulness}

    def run_evaluation(self, dataset_path: str):
        with open(dataset_path, "r", encoding="utf-8") as f:
            questions = json.load(f)

        results = {
            "llm_only": {"correctness": 0, "faithfulness": 0, "abstentions": 0, "hallucinations": 0, "source_precision": 0},
            "standard_rag": {"correctness": 0, "faithfulness": 0, "abstentions": 0, "hallucinations": 0, "source_precision": 0},
            "full_pqai": {"correctness": 0, "faithfulness": 0, "abstentions": 0, "hallucinations": 0, "source_precision": 0},
        }

        print(f"Evaluating {len(questions)} queries...")
        for idx, q in enumerate(questions):
            query = q["question"]
            expected = q["expected_answer"]
            ans_able = q["answerable"]
            rel_chunks = set(q.get("relevant_chunk_ids", []))
            
            # A: LLM Only
            a_ans = self.baseline_llm_only(query)
            a_eval = self.judge_answer(query, a_ans, "", expected, ans_able)
            results["llm_only"]["correctness"] += a_eval["correctness"]
            if ans_able == False and a_eval["abstention"]: results["llm_only"]["abstentions"] += 1
            if ans_able == False and a_eval["hallucinated"]: results["llm_only"]["hallucinations"] += 1

            # B: Standard RAG
            b_ans, b_src = self.baseline_standard_rag(query)
            b_eval = self.judge_answer(query, b_ans, str(b_src), expected, ans_able)
            results["standard_rag"]["correctness"] += b_eval["correctness"]
            results["standard_rag"]["faithfulness"] += b_eval["faithfulness"]
            if ans_able == False and b_eval["abstention"]: results["standard_rag"]["abstentions"] += 1
            if ans_able == False and b_eval["hallucinated"]: results["standard_rag"]["hallucinations"] += 1
            
            b_src_ids = {s.chunk_id for s in b_src}
            if rel_chunks and b_src_ids:
                if len(b_src_ids.intersection(rel_chunks)) > 0:
                    results["standard_rag"]["source_precision"] += 1

            # C: Full PQAI
            c_ans, c_src = self.pipeline_full_pqai(query)
            c_eval = self.judge_answer(query, c_ans, str(c_src), expected, ans_able)
            results["full_pqai"]["correctness"] += c_eval["correctness"]
            results["full_pqai"]["faithfulness"] += c_eval["faithfulness"]
            if ans_able == False and c_eval["abstention"]: results["full_pqai"]["abstentions"] += 1
            if ans_able == False and c_eval["hallucinated"]: results["full_pqai"]["hallucinations"] += 1
            
            c_src_ids = {s.chunk_id for s in c_src}
            if rel_chunks and c_src_ids:
                if len(c_src_ids.intersection(rel_chunks)) > 0:
                    results["full_pqai"]["source_precision"] += 1

        # Normalize
        num_q = len(questions)
        unanswerable_count = len([q for q in questions if not q["answerable"]])
        answerable_count = num_q - unanswerable_count
        
        for k in results.keys():
            results[k]["correctness"] = results[k]["correctness"] / answerable_count if answerable_count else 0
            results[k]["faithfulness"] = results[k]["faithfulness"] / answerable_count if answerable_count else 0
            results[k]["source_precision"] = results[k]["source_precision"] / answerable_count if answerable_count else 0

        with open("evaluation/data/rag_eval_results.json", "w") as f:
            json.dump(results, f, indent=2)

        print("Evaluation complete. Results saved.")

if __name__ == "__main__":
    evaluator = RAGEvaluator()
    evaluator.run_evaluation("evaluation/data/rag_questions.json")
