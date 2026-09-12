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
        # A true LLM-as-a-judge system using the LLM Service
        judge_prompt = f"""
        You are evaluating an AI answering system.
        Evaluate the following answer.

        Question: {query}
        Expected Answer: {expected}
        Generated Answer: {answer}
        Provided Context: {context}
        Is Answerable: {is_answerable}

        Return ONLY a JSON object with this strict schema:
        {{
            "correctness": <0-4>,
            "faithfulness": <0-4>,
            "citation_correctness": <0-4>,
            "hallucination": <true/false>,
            "abstention_correct": <true/false>,
            "reason": "<explanation>"
        }}
        """

        response = self.judge.generate("Evaluate this result", judge_prompt)
        
        # Parse the JSON response
        try:
            clean_json = response.strip().strip('`').removeprefix('json').strip()
            data = json.loads(clean_json)
            # Ensure fields exist
            return {
                "correctness": int(data.get("correctness", 0)),
                "faithfulness": int(data.get("faithfulness", 0)),
                "citation_correctness": int(data.get("citation_correctness", 0)),
                "hallucination": bool(data.get("hallucination", False)),
                "abstention_correct": bool(data.get("abstention_correct", False)),
                "reason": str(data.get("reason", "No reason provided."))
            }
        except Exception as e:
            # If parsing fails or the LLM was in mock mode, safely degrade
            # But the user specifies: "If the judge returns malformed JSON... mark the individual evaluation as failed. Do not silently convert failures into passing scores."
            return {
                "correctness": 0,
                "faithfulness": 0,
                "citation_correctness": 0,
                "hallucination": False,
                "abstention_correct": False,
                "reason": f"Evaluation failed or degraded to mock. Error: {str(e)} | Raw: {response[:100]}"
            }

    def run_evaluation(self, dataset_path: str):
        with open(dataset_path, "r", encoding="utf-8") as f:
            questions = json.load(f)

        results = []

        print(f"Evaluating {len(questions)} queries...")
        for q in questions:
            query = q["question"]
            expected = q["expected_answer"]
            ans_able = q["answerable"]
            
            # Baseline A: LLM Only
            a_ans = self.baseline_llm_only(query)
            a_eval = self.judge_answer(query, a_ans, "", expected, ans_able)

            # Baseline B: Standard RAG
            b_ans, b_src = self.baseline_standard_rag(query)
            b_eval = self.judge_answer(query, b_ans, str(b_src), expected, ans_able)

            # Baseline C: Full PQAI
            c_ans, c_src = self.pipeline_full_pqai(query)
            c_eval = self.judge_answer(query, c_ans, str(c_src), expected, ans_able)

            results.append({
                "question_id": q["id"],
                "category": q["category"],
                "question": query,
                "answerable": ans_able,
                "expected_answer": expected,
                "baseline_llm": {
                    "answer": a_ans,
                    "evaluation": a_eval
                },
                "standard_rag": {
                    "answer": b_ans,
                    "sources": [s.chunk_id for s in b_src],
                    "evaluation": b_eval
                },
                "full_pqai": {
                    "answer": c_ans,
                    "sources": [s.chunk_id for s in c_src],
                    "evaluation": c_eval
                }
            })

        with open("evaluation/data/rag_eval_results.json", "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2)

        print("Evaluation complete. Results saved.")

if __name__ == "__main__":
    evaluator = RAGEvaluator()
    evaluator.run_evaluation("evaluation/data/rag_questions.json")
