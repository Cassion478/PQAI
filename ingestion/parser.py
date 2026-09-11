import re

class TextNormalizer:
    @staticmethod
    def normalize(text: str) -> str:
        if not text:
            return ""
        # Remove repeated newlines (more than 2)
        text = re.sub(r'\n{3,}', '\n\n', text)
        # Remove weird whitespaces but keep newlines
        text = re.sub(r'[ \t]+', ' ', text)
        return text.strip()
