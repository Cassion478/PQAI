from dataclasses import dataclass
from typing import List, Dict

@dataclass
class EvalDocument:
    doc_id: str
    content: str

@dataclass
class EvalQuery:
    query_id: str
    query_text: str
    relevant_doc_ids: List[str]

# A deterministic synthetic corpus intended solely to test the functional mechanics of evaluation.
# It is specifically constructed to highlight the differences between retrieval approaches.
SYNTHETIC_CORPUS = [
    # Semantic Match: Shares conceptual meaning with "Cupertino", "sandbox", but completely avoids the exact words "Apple", "iOS", "constraints".
    EvalDocument("doc-semantic", "The mobile operating system from the Cupertino company places strict sandbox restrictions on applications."),
    
    # Keyword Match: Uses the exact terminology "Apple", "constraints", "iOS", but the semantic meaning is completely unrelated.
    EvalDocument("doc-keyword", "We analyzed the constraints of apple cultivation in iOS (Indian Ocean States)."),
    
    # Mixed Match: Uses both the exact terminology and carries the semantic meaning.
    EvalDocument("doc-mixed", "Apple iOS imposes tight memory constraints on background processes."),
    
    # Distractors
    EvalDocument("doc-distractor-1", "Quantum physics is a fundamentally different discipline that relies on superposition."),
    EvalDocument("doc-distractor-2", "B-tree indexes are balanced tree structures commonly used in relational databases."),
    EvalDocument("doc-distractor-3", "The quick brown fox jumps over the lazy dog.")
]

EVAL_QUERIES = [
    # Query A - Semantic: Tests the system's ability to find related concepts without exact keyword overlap.
    EvalQuery("query-A", "Apple iOS constraints", ["doc-mixed", "doc-semantic"]),
    
    # Query B - Exact Terminology: Tests the system's ability to locate a highly specific string.
    EvalQuery("query-B", "Indian Ocean States cultivation", ["doc-keyword"]),
    
    # Query C - Distractor/Irrelevant: A query where very little matches well.
    EvalQuery("query-C", "Relational database index structures", ["doc-distractor-2"])
]
