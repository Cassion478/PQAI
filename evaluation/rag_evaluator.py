import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv
load_dotenv()

from db.migrate import get_connection
from generation.llm_service import LLMService
from generation.context_builder import ContextBuilder
from retrieval.hybrid_search import HybridSearchService
from retrieval.sibling_expansion import SiblingExpansionHybridSearchService
from retrieval.cross_encoder import CrossEncoderService
from retrieval.reranker import Reranker
from retrieval.vector_search import VectorSearchService
from retrieval.keyword_search import KeywordSearchService

class RAGEvaluator:
    def __init__(self):
        self.conn = get_connection()
        
        # Proper instantiations matching the actual codebase
        # Let's instantiate them exactly as the old code did
        from ingestion.embedding import EmbeddingService
        emb = EmbeddingService()
        from retrieval.vector_search import VectorRepository
        v_repo = VectorRepository(self.conn)
        from retrieval.keyword_search import KeywordRepository
        k_repo = KeywordRepository(self.conn)
        
        self.vector_search = VectorSearchService(emb, v_repo)
        self.keyword_search = KeywordSearchService(k_repo)
        
        self.standard_hybrid = HybridSearchService(self.vector_search, self.keyword_search)
        self.sibling_hybrid = SiblingExpansionHybridSearchService(self.conn, self.vector_search, self.keyword_search)
        
        cross = CrossEncoderService()
        self.reranker = Reranker(cross)
        self.context_builder = ContextBuilder(self.conn)
        
        self.generator = LLMService(role="generator")
        self.judge = LLMService(role="judge")
        
        self.results_path = "evaluation/data/rag_eval_results.json"
        
    def baseline_llm_only(self, query: str) -> str:
        return self.generator.generate(query, context="No additional context provided.")

    def judge_all_answers(self, query: str, expected: str, ans_able: bool, a_ans: str, b_ans: str, b_src: str, c_ans: str, c_src: str) -> dict:
        prompt = (
            f"You are an expert evaluator grading three RAG pipeline answers.\n\n"
            f"Question: {query}\n"
            f"Answerable from context? {ans_able}\n"
            f"Expected Answer/Fact: {expected}\n\n"
            f"Candidate A (LLM Only):\n{a_ans}\n\n"
            f"Candidate B (Standard RAG):\n{b_ans}\nSources: {b_src}\n\n"
            f"Candidate C (Full PQAI):\n{c_ans}\nSources: {c_src}\n\n"
            f"Evaluate all three candidates. Output ONLY a valid JSON object with the following exact structure and keys:\n"
            f"{{\n"
            f"  \"baseline_llm\": {{\"correctness\": 0, \"faithfulness\": 0, \"citation_correctness\": 0, \"hallucination\": false, \"abstention_correct\": false, \"reason\": \"\"}},\n"
            f"  \"standard_rag\": {{\"correctness\": 0, \"faithfulness\": 0, \"citation_correctness\": 0, \"hallucination\": false, \"abstention_correct\": false, \"reason\": \"\"}},\n"
            f"  \"full_pqai\": {{\"correctness\": 0, \"faithfulness\": 0, \"citation_correctness\": 0, \"hallucination\": false, \"abstention_correct\": false, \"reason\": \"\"}}\n"
            f"}}\n"
            f"Do not include markdown blocks like ```json."
        )
        
        response = self.judge.generate("Evaluate the provided candidate answers strictly according to the schema.", prompt, is_judge=True)
        if "429" in response or "LLM generation failed" in response:
            return {"error": response}

        clean_json = response.strip().strip('`').removeprefix('json').strip()
        try:
            return json.loads(clean_json)
        except Exception as e:
            print(f"JSON parsing failed. Raw response:\n{clean_json}")
            return {"error": "Malformed JSON"}

    def run_evaluation(self, dataset_path: str):
        with open(dataset_path, "r", encoding="utf-8") as f:
            questions = json.load(f)

        # 1. Load progress
        state = {}
        if os.path.exists(self.results_path):
            try:
                with open(self.results_path, "r", encoding="utf-8") as f:
                    state = json.load(f)
            except:
                pass

        # 2. Initialize missing questions
        for q in questions:
            qid = q["id"]
            if qid not in state:
                state[qid] = {
                    "question_id": qid,
                    "category": q["category"],
                    "question": q["question"],
                    "answerable": q["answerable"],
                    "expected_answer": q["expected_answer"],
                    "status": "PENDING",
                    "context_b_ready": False,
                    "context_c_ready": False
                }

        # 3. Retrieval Phase (Safe DB usage)
        print("--- Retrieval Phase ---")
        for qid, data in state.items():
            if not data.get("context_b_ready"):
                raw_results_b = self.standard_hybrid.search(data["question"], top_k=5)
                ctx_b, src_b = self.context_builder.build(raw_results_b)
                data["context_b"] = ctx_b
                data["sources_b"] = [s.chunk_id for s in src_b]
                data["context_b_ready"] = True
            
            if not data.get("context_c_ready"):
                raw_results_c = self.sibling_hybrid.search(data["question"], top_k=50)
                reranked_c = self.reranker.rerank(data["question"], raw_results_c, top_k=5)
                ctx_c, src_c = self.context_builder.build(reranked_c)
                data["context_c"] = ctx_c
                data["sources_c"] = [s.chunk_id for s in src_c]
                data["context_c_ready"] = True
                
        self.conn.close() # Close DB to prevent timeouts
        
        # Save retrieval progress
        with open(self.results_path, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)

        # 4. Generation Phase (Bulk)
        print("--- Generation Phase ---")
        for qid, data in state.items():
            if data.get("status") == "COMPLETED":
                continue
                
            print(f"Generating answers for {qid} ({data['category']})...")
            
            if "a_ans" not in data:
                ans = self.generator.generate(data["question"], context="No additional context provided.")
                if "429" in ans or "failed" in ans:
                    print(f"RATE_LIMITED or FAILED during generation (A). Pausing.")
                    break
                data["a_ans"] = ans
                
            if "b_ans" not in data:
                ans = self.generator.generate(data["question"], data["context_b"])
                if "429" in ans or "failed" in ans:
                    print(f"RATE_LIMITED or FAILED during generation (B). Pausing.")
                    break
                data["b_ans"] = ans

            if "c_ans" not in data:
                ans = self.generator.generate(data["question"], data["context_c"])
                if "429" in ans or "failed" in ans:
                    print(f"RATE_LIMITED or FAILED during generation (C). Pausing.")
                    break
                data["c_ans"] = ans
                
            # Save incremental progress
            with open(self.results_path, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=2)

        # 5. Judging Phase (Bulk)
        print("--- Evaluation Phase ---")
        for qid, data in state.items():
            if data.get("status") == "COMPLETED":
                continue
                
            if "a_ans" not in data or "b_ans" not in data or "c_ans" not in data:
                print(f"Skipping judging for {qid} as generations are incomplete.")
                continue

            print(f"  Judging {qid}...")
            judgements = self.judge_all_answers(
                data["question"], data["expected_answer"], data["answerable"],
                data["a_ans"], data["b_ans"], str(data["sources_b"]), data["c_ans"], str(data["sources_c"])
            )
            
            if "error" in judgements:
                if "429" in judgements["error"] or "Timeout" in judgements["error"]:
                    print(f"RATE_LIMITED or Timeout during judging. Pausing.")
                    break
                else:
                    print(f"Judge returned malformed output: {judgements['error']}")
                    data["status"] = "FAILED"
            else:
                data["eval_a"] = judgements.get("baseline_llm", {})
                data["eval_b"] = judgements.get("standard_rag", {})
                data["eval_c"] = judgements.get("full_pqai", {})
                data["status"] = "COMPLETED"
                print(f"  {qid} COMPLETED.")
            
            # Save incremental progress
            with open(self.results_path, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=2)

        completed = sum(1 for d in state.values() if d.get("status") == "COMPLETED")
        pending = sum(1 for d in state.values() if d.get("status") == "PENDING")
        failed = sum(1 for d in state.values() if d.get("status") == "FAILED")
        
        print(f"\nEvaluation run finished.")
        print(f"COMPLETED: {completed}/{len(state)}")
        print(f"PENDING: {pending}")
        print(f"FAILED: {failed}")

if __name__ == "__main__":
    evaluator = RAGEvaluator()
    evaluator.run_evaluation("evaluation/data/rag_questions.json")
