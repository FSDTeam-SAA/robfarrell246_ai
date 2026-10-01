"""Base agent abstraction; concrete tools and graphs belong in their dedicated folders."""

from abc import ABC, abstractmethod


class BaseAgent(ABC):
    """Define the minimal contract for an agent workflow."""

    @abstractmethod
    def run(self, task: str) -> str:
        """Execute an agent task and return its result."""
