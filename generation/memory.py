import os
from typing import List, Dict

class ConversationMemory:
    """
    Lightweight, in-memory session-based conversation history.
    """
    def __init__(self):
        self.sessions: Dict[str, List[Dict[str, str]]] = {}
        self.max_turns = int(os.getenv("CONVERSATION_MAX_TURNS", "10"))

    def add_turn(self, session_id: str, user_query: str, assistant_response: str):
        if not session_id:
            return

        if session_id not in self.sessions:
            self.sessions[session_id] = []
            
        self.sessions[session_id].append({
            "user": user_query,
            "assistant": assistant_response
        })
        
        # Enforce bounded history
        if len(self.sessions[session_id]) > self.max_turns:
            # Keep the most recent `max_turns`
            self.sessions[session_id] = self.sessions[session_id][-self.max_turns:]

    def get_history(self, session_id: str) -> List[Dict[str, str]]:
        if not session_id:
            return []
        return self.sessions.get(session_id, [])

    def clear_session(self, session_id: str):
        if session_id in self.sessions:
            del self.sessions[session_id]
