import os
import logging
import time
import requests

logger = logging.getLogger(__name__)

class LLMService:
    def __init__(self, role: str = "generator"):
        self.role = role.upper() # "GENERATOR" or "JUDGE"

        # Check specific config first
        self.provider = os.getenv(f"{self.role}_PROVIDER")
        self.model_name = os.getenv(f"{self.role}_MODEL")

        # Fallback to general LLM config
        if not self.provider:
            self.provider = os.getenv("LLM_PROVIDER")
        if not self.model_name:
            self.model_name = os.getenv("LLM_MODEL")

        self.openai_api_key = os.getenv("OPENAI_API_KEY")
        self.gemini_api_key = os.getenv("GEMINI_API_KEY")

        # Autodetect if provider not explicitly set
        if not self.provider:
            if self.gemini_api_key:
                self.provider = "gemini"
            elif self.openai_api_key:
                self.provider = "openai"
            else:
                self.provider = "mock"

        self.provider = self.provider.lower()

        if self.provider == "gemini":
            from google import genai
            self.client = genai.Client(api_key=self.gemini_api_key)
            self.model_name = self.model_name or "gemini-3.5-flash"
        elif self.provider == "openai":
            from openai import OpenAI
            self.client = OpenAI(api_key=self.openai_api_key)
            self.model_name = self.model_name or "gpt-4o-mini"
        elif self.provider == "openrouter":
            from openai import OpenAI
            self.openrouter_api_key = os.getenv("OPENROUTER_API_KEY")
            self.client = OpenAI(
                base_url="https://openrouter.ai/api/v1",
                api_key=self.openrouter_api_key,
            )
            self.model_name = self.model_name or "openai/gpt-4o-mini"
        elif self.provider == "ollama":
            self.base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip('/')
            self.model_name = self.model_name or "mistral:latest"
            self.client = "ollama"
        else:
            self.client = None
            self.model_name = "mock-model"

    def _generate_ollama(self, prompt: str, json_mode: bool = False) -> str:
        url = f"{self.base_url}/api/generate"
        payload = {
            "model": self.model_name,
            "prompt": prompt,
            "stream": False
        }
        if json_mode:
            payload["format"] = "json"

        response = requests.post(url, json=payload, timeout=120)
        response.raise_for_status()
        return response.json().get("response", "")

    def generate(self, query: str, context: str, is_judge: bool = False) -> str:
        if is_judge:
            # For the judge prompt, `query` actually holds a system instruction, and `context` holds the real prompt.
            # (Legacy compatibility from how RAGEvaluator calls it: generate("Evaluate...", prompt))
            prompt = f"{query}\n\n{context}"
        else:
            prompt = (
                f"You are a scientific research assistant.\n"
                f"Use the following retrieved context to answer the question.\n"
                f"If the context does not contain the answer, politely state that you do not have enough information.\n\n"
                f"CRITICAL INSTRUCTION FOR CITATIONS:\n"
                f"You MUST cite your factual claims using the exact source numbers provided in brackets, e.g., [1] or [2].\n"
                f"Only use source numbers that actually exist in the context.\n"
                f"Never invent source IDs. Do not fabricate papers, authors, titles, or findings.\n"
                f"Do not use multiple incompatible citation formats. Use ONLY [N].\n\n"
                f"Context:\n{context}\n\n"
                f"Question:\n{query}"
            )

        if not self.client:
            return f"This is a mock response because no valid provider was found. I would have answered: {query}"

        try:
            for attempt in range(3):
                try:
                    if self.provider == "gemini":
                        time.sleep(4)  # Respect free tier rate limits (15 RPM)
                        response = self.client.models.generate_content(
                            model=self.model_name,
                            contents=prompt
                        )
                        return response.text
                    elif self.provider == "openai" or self.provider == "openrouter":
                        response = self.client.chat.completions.create(
                            model=self.model_name,
                            messages=[
                                {"role": "system", "content": "You are a helpful research assistant."},
                                {"role": "user", "content": prompt}
                            ],
                            temperature=0.0
                        )
                        return response.choices[0].message.content or ""
                    elif self.provider == "ollama":
                        # JSON formatting is beneficial for judge calls
                        return self._generate_ollama(prompt, json_mode=is_judge)

                except Exception as e:
                    if "429" in str(e) and attempt < 2:
                        logger.warning(f"Rate limit hit. Retrying in 15 seconds... (Attempt {attempt+1}/3)")
                        time.sleep(15)
                    else:
                        raise e
        except Exception as e:
            logger.error(f"LLM generation failed: {e}")
            return f"LLM generation failed: {e}"

    def generate_stream(self, query: str, context: str):
        prompt = (
            f"You are a scientific research assistant.\n"
            f"Use the following retrieved context to answer the question.\n"
            f"If the context does not contain the answer, politely state that you do not have enough information.\n\n"
            f"CRITICAL INSTRUCTION FOR CITATIONS:\n"
            f"You MUST cite your factual claims using the exact source numbers provided in brackets, e.g., [1] or [2].\n"
            f"Only use source numbers that actually exist in the context.\n"
            f"Never invent source IDs. Do not fabricate papers, authors, titles, or findings.\n"
            f"Do not use multiple incompatible citation formats. Use ONLY [N].\n\n"
            f"Context:\n{context}\n\n"
            f"Question:\n{query}"
        )

        if not self.client:
            yield "This is a mock streamed response."
            return

        try:
            if self.provider == "gemini":
                response = self.client.models.generate_content_stream(
                    model=self.model_name,
                    contents=prompt
                )
                for chunk in response:
                    if chunk.text:
                        yield chunk.text
            elif self.provider == "openai" or self.provider == "openrouter":
                response = self.client.chat.completions.create(
                    model=self.model_name,
                    messages=[
                        {"role": "system", "content": "You are a helpful research assistant."},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.0,
                    stream=True
                )
                for chunk in response:
                    if chunk.choices and chunk.choices[0].delta and chunk.choices[0].delta.content:
                        yield chunk.choices[0].delta.content
            elif self.provider == "ollama":
                url = f"{self.base_url}/api/generate"
                payload = {
                    "model": self.model_name,
                    "prompt": prompt,
                    "stream": True
                }
                import json
                response = requests.post(url, json=payload, stream=True, timeout=120)
                response.raise_for_status()
                for line in response.iter_lines():
                    if line:
                        data = json.loads(line)
                        if "response" in data:
                            yield data["response"]
        except Exception as e:
            logger.error(f"LLM streaming failed: {e}")
            yield "\n[Error: Provider streaming failed. Please try again.]"
