import logging
from typing import List, Dict
from generation.llm_service import LLMService

logger = logging.getLogger(__name__)

class QueryRewriter:
    def __init__(self, llm_service: LLMService):
        self.llm_service = llm_service

    def rewrite(self, query: str, history: List[Dict[str, str]]) -> str:
        """
        Rewrites a follow-up query to be standalone based on conversation history.
        If the history is empty or the query is already standalone, returns it unchanged.
        """
        if not history:
            return query

        # Format history string
        history_lines = []
        for turn in history:
            history_lines.append(f"User: {turn['user']}")
            history_lines.append(f"Assistant: {turn['assistant']}")
        
        history_str = "\n".join(history_lines)
        
        prompt = (
            f"Given the following conversation history and a follow-up question, "
            f"rewrite the follow-up question to be a standalone query that can be used for search.\n"
            f"Do not answer the question. Do not add facts not present in the history.\n"
            f"If the follow-up question is already standalone, return it exactly as is.\n"
            f"If you cannot safely resolve an ambiguity, preserve the original question.\n\n"
            f"History:\n{history_str}\n\n"
            f"Follow-up Question: {query}\n\n"
            f"Standalone Query:"
        )

        try:
            # We use is_judge=True because it forces raw string return rather than RAG prompting
            # in LLMService.generate (where is_judge treats `query` as system and `context` as user).
            # Wait, `is_judge` in LLMService does: prompt = f"{query}\n\n{context}"
            # Let's pass the instruction as the system instruction (query arg) and the context as empty.
            rewritten = self.llm_service.generate(
                query="You are a helpful query rewriter.",
                context=prompt,
                is_judge=True
            ).strip()
            
            # Clean up potential LLM conversational wrapper
            if rewritten.startswith('"') and rewritten.endswith('"'):
                rewritten = rewritten[1:-1]
            if rewritten.lower().startswith("standalone query:"):
                rewritten = rewritten[len("standalone query:"):].strip()
                
            # Fallback if empty
            if not rewritten:
                return query
                
            return rewritten
            
        except Exception as e:
            logger.error(f"Failed to rewrite query: {e}")
            return query
