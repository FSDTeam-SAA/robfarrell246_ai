"""Agent use-case boundary; HTTP routing and individual tools do not belong here."""


class AgentService:
    """Orchestrate agent runs once it is implemented."""

    def run(self, task: str) -> str:
        """Run an agent task."""
        raise NotImplementedError("Implement AgentService.run with an agent workflow.")
