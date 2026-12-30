import json
import os
from typing import Literal

from google import genai
from google.genai import types
from pydantic import BaseModel, Field


class VerdictSchema(BaseModel):
    fit_call: Literal["Strong Fit", "Moderate Fit", "Poor Fit"]
    confidence: int = Field(ge=0, le=100)
    reasoning: str = Field(description="Concise reasoning explaining WHY this company fits or does not fit.")
    evidence: list[str] = Field(description="Specific claims tied explicitly to source_type (e.g. '[website_playwright]: ...').")
    follow_up_question: str = Field(description="One sharp, company-specific discovery question.")


FIT_DEFINITION = """
A company is a 'Strong Fit' for LH2 AI Labs automation partnerships if:
1. It is an active B2B SaaS, tech, or high-volume operations business with clear product/pricing or APIs.
2. It shows signs of growth, hiring, or active public momentum (news, careers page, or GitHub activity).
3. It likely has repeatable internal or customer-facing workflows that AI agents can automate.
'Moderate Fit' = partial signals or unclear automation need.
'Poor Fit' = dead site, non-relevant local/personal page, or zero operational scale signals.
"""


def judge_company(name: str, website: str, signals: list[dict]) -> dict:
    successful_count = sum(1 for s in signals if s["success"])

    if successful_count == 0:
        return {
            "fit_call": "Poor Fit",
            "confidence": 15,
            "reasoning": "All enrichment signals failed or returned no data; insufficient evidence to evaluate fit.",
            "evidence": [f"[{s['source_type']}]: Failed - {s['error']}" for s in signals],
            "follow_up_question": f"Is {website or name} currently active under a different domain?",
        }

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    prompt = f"""
You are a rigorous Founder's Office automation analyst.
Evaluate whether '{name}' ({website}) is a good fit based STRICTLY on the collected signals below.
Do NOT invent facts. Every evidence bullet MUST cite the signal source_type in brackets.
If signals are missing or failed, explicitly lower your confidence score.

FIT CRITERIA:
{FIT_DEFINITION}

COLLECTED SIGNALS:
{json.dumps(signals, indent=2)}
"""
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=VerdictSchema,
            temperature=0.2,
        ),
    )

    verdict = VerdictSchema.model_validate_json(response.text).model_dump()

    # Cap confidence when evidence is incomplete
    if successful_count == 1:
        verdict["confidence"] = min(verdict["confidence"], 45)
    elif successful_count == 2:
        verdict["confidence"] = min(verdict["confidence"], 75)

    return verdict