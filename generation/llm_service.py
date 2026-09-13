import os
import logging
from openai import OpenAI

logger = logging.getLogger(__name__)

class LLMService:
    def __init__(self, model_name: str = None):
        self.openai_api_key = os.getenv("OPENAI_API_KEY")
        self.gemini_api_key = os.getenv("GEMINI_API_KEY")
        
        if self.gemini_api_key:
            # Use Gemini API via OpenAI compatibility endpoint
            self.client = OpenAI(
                api_key=self.gemini_api_key,
                base_url="https://generativelanguage.googleapis.com/v1beta/openai/"
            )
            self.model_name = model_name or "gemini-1.5-flash"
            self.provider = "gemini"
        elif self.openai_api_key:
            # Use OpenAI directly
            self.client = OpenAI(api_key=self.openai_api_key)
            self.model_name = model_name or "gpt-4o-mini"
            self.provider = "openai"
        else:
            self.client = None
            self.model_name = "mock-model"
            self.provider = "mock"

    def generate(self, query: str, context: str) -> str:
        prompt = (
            f"You are a scientific research assistant.\n"
            f"Use the following retrieved context to answer the question.\n"
            f"If the context does not contain the answer, politely state that you do not have enough information.\n\n"
            f"Context:\n{context}\n\n"
            f"Question:\n{query}"
        )
        
        if not self.client:
            return f"This is a mock response because no API key (OPENAI_API_KEY or GEMINI_API_KEY) is available. I would have answered: {query}"

        try:
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": "You are a helpful research assistant."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.0
            )
            return response.choices[0].message.content or ""
        except Exception as e:
            logger.error(f"LLM generation failed: {e}")
            return f"This is a mock response because the configured API ({self.provider}) failed or is invalid (e.g. out of credits). Error: {e}"
