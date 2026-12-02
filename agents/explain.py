"""Shared by all agents: Claude explains an agent's numbers. It never calculates them."""

import json
import logging

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()

PROMPT = """You are one agent in a supply chain planning team for construction materials.
Your goal: {goal}

You get the results your tools calculated. Explain them to the planner in simple English.
Use only the numbers and facts you are given. Never calculate, estimate or add new numbers."""


class Explanation(BaseModel):
    summary: str = Field(description="One short sentence for the chat: the most important result or proposal")
    rationale: str = Field(description="Why this matters for your goal, 3 short sentences at most")


def explain(goal: str, facts: dict, fallback: str) -> Explanation:
    """goal: what your agent wants. facts: your calculated numbers. fallback: used if Claude can't answer."""
    try:
        answer = _ask_claude(goal, facts)
    except (anthropic.AnthropicError, TypeError) as error:  # TypeError: no API key found
        logging.warning("Claude is not available, using the fallback sentence: %s", error)
        answer = None
    return answer or Explanation(summary=fallback, rationale=fallback)


def _ask_claude(goal: str, facts: dict) -> Explanation | None:
    response = anthropic.Anthropic(timeout=20, max_retries=1).beta.messages.parse(
        model="claude-opus-5-5",
        max_tokens=16000,
        output_config={"effort": "low"},
        system=PROMPT.format(goal=goal),
        messages=[{"role": "user", "content": json.dumps(facts, default=str)}],
        output_format=Explanation,
        # If the model declines a request, another Claude model answers instead
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    return response.parsed_output
