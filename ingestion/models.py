from dataclasses import dataclass, field
from typing import List
from datetime import datetime

@dataclass
class ArxivPaper:
    arxiv_id: str
    title: str
    abstract: str
    authors: List[str] = field(default_factory=list)
    categories: List[str] = field(default_factory=list)
    published: datetime = field(default_factory=datetime.now)
    updated: datetime = field(default_factory=datetime.now)
    
    @property
    def content(self) -> str:
        """For Milestone 2, content is Title + Abstract."""
        return f"{self.title}\n\n{self.abstract}"
