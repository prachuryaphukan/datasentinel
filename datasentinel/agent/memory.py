"""
Agent memory — sliding window context management for multi-step investigations.
"""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class AgentStep:
    """A single step in the agent's investigation."""
    step_number: int
    phase: str  # plan, act, observe, reflect
    reasoning: str
    tool_name: Optional[str] = None
    tool_input: Optional[str] = None
    tool_output: Optional[str] = None
    timestamp: str = ""

    def to_dict(self) -> dict:
        return {
            "step_number": self.step_number,
            "phase": self.phase,
            "reasoning": self.reasoning,
            "tool_name": self.tool_name,
            "tool_input": self.tool_input,
            "tool_output": self.tool_output,
            "timestamp": self.timestamp,
        }

    def to_context_string(self) -> str:
        """Format this step for inclusion in the LLM context window."""
        parts = [f"### Step {self.step_number} ({self.phase.upper()})"]
        parts.append(f"**Reasoning:** {self.reasoning}")
        if self.tool_name:
            parts.append(f"**Tool:** `{self.tool_name}({self.tool_input})`")
        if self.tool_output:
            # Truncate long outputs
            output = self.tool_output
            if len(output) > 1500:
                output = output[:1500] + "\n\n_... (truncated)_"
            parts.append(f"**Result:**\n{output}")
        return "\n".join(parts)


@dataclass
class AgentMemory:
    """
    Manages the agent's investigation context.
    Uses a sliding window to keep context within LLM limits.
    """
    steps: list[AgentStep] = field(default_factory=list)
    max_context_steps: int = 6  # Keep last N steps in full detail

    def add_step(self, step: AgentStep):
        self.steps.append(step)

    def get_context_string(self) -> str:
        """Build the context string for the LLM, with summarization for older steps."""
        if not self.steps:
            return "_No previous steps_"

        parts = []

        # Summarize older steps
        if len(self.steps) > self.max_context_steps:
            old_steps = self.steps[:-self.max_context_steps]
            summary = self._summarize_steps(old_steps)
            parts.append(f"**Summary of earlier steps (1-{len(old_steps)}):** {summary}")
            parts.append("---")

        # Full detail for recent steps
        recent = self.steps[-self.max_context_steps:]
        for step in recent:
            parts.append(step.to_context_string())
            parts.append("")

        return "\n".join(parts)

    def _summarize_steps(self, steps: list[AgentStep]) -> str:
        """Create a brief summary of older investigation steps."""
        summaries = []
        for s in steps:
            tool_info = f" (used {s.tool_name})" if s.tool_name else ""
            summaries.append(f"Step {s.step_number}: {s.phase}{tool_info} — {s.reasoning[:100]}")
        return "\n".join(summaries)

    def get_evidence_summary(self) -> str:
        """Summarize all evidence gathered (tool outputs)."""
        evidence = []
        for s in self.steps:
            if s.tool_output and s.tool_name:
                output_preview = s.tool_output[:300]
                evidence.append(f"- **{s.tool_name}:** {output_preview}")
        return "\n".join(evidence) if evidence else "_No evidence gathered yet_"

    def to_dict_list(self) -> list[dict]:
        return [s.to_dict() for s in self.steps]
