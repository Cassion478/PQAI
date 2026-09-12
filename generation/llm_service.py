import os
import logging
from typing import Optional
from openai import OpenAI

logger = logging.getLogger("generation.llm")

class LLMService:
    def __init__(self, model_name: str = "gpt-4o-mini"):
        self.model_name = model_name
        self.api_key = os.environ.get("OPENAI_API_KEY")
        if self.api_key:
            self.client = OpenAI(api_key=self.api_key)
        else:
            self.client = None
            logger.warning("OPENAI_API_KEY is not set. LLMService will run in mock mode or fail.")

    def generate(self, query: str, context: str) -> str:
        if not self.client:
            # Fallback for testing/missing credentials
            return "This is a mock response because OPENAI_API_KEY is missing. I would have answered: " + query

        system_prompt = (
            "You are an expert scientific assistant. "
            "Use the provided context to answer the user's question. "
            "Always ground your answer strictly in the provided context. "
            "If the context does not contain the answer, politely state that you do not have enough information."
        )

        user_prompt = f"Context:\n{context}\n\nQuestion:\n{query}"

        try:
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.0
            )
            return response.choices[0].message.content or ""
        except Exception as e:
            logger.error(f"LLM generation failed: {e}")
            return f"This is a mock response because OPENAI_API_KEY is invalid. I would have answered: {query}"
