"""Chat use-case boundary; transport handling and prompt text do not belong here."""


class ChatService:
    """Orchestrate chat behavior once it is implemented."""

    def reply(self, message: str) -> str:
        """Reply to a chat request."""
        raise NotImplementedError("Implement ChatService.reply with chatbot orchestration.")
