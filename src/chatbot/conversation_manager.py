"""Conversation lifecycle skeleton; storage providers and HTTP endpoints do not belong here."""


class ConversationManager:
    """Coordinate conversation state and memory after a storage design is chosen."""

    def get_context(self, conversation_id: str) -> list[str]:
        """Return context for a conversation when implemented."""
        raise NotImplementedError("Implement conversation-memory retrieval.")
