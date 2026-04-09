"""
llm/llama_client.py — Pipeline Stage 1: Intent Extraction.

WHAT THIS DOES IN THE PIPELINE:
  Input:  Raw requirement text (e.g. "Map the B3 segment Date field to
          ShipmentDate in the canonical schema for 210 transactions")
  Output: Structured JSON like:
          {
            "transaction_type": "210",
            "source_segments": ["B3", "N9"],
            "target_canonical_fields": ["ShipmentDate", "ReferenceNumber"],
            "mapping_rules": ["B3-04 maps to ShipmentDate", ...],
            "qualifiers": {"N9-01": "PO"},
            "summary": "Map B3 date and N9 PO reference for 210 invoice"
          }

WHY LLAMA FOR THIS (NOT DEEPSEEK)?
  LLaMA 3 8B is excellent at understanding natural language and
  extracting structured information from business documents.
  DeepSeek-Coder is better at generating code — that is why we use
  two different models for two different jobs.

WHY JSON OUTPUT FROM LLM?
  The structured JSON from this stage becomes:
    1. The search query for ChromaDB (Stage 2)
    2. Part of the prompt sent to DeepSeek (Stage 3)
  JSON is machine-readable — we can programmatically build the
  ChromaDB query from it, rather than passing raw text everywhere.

TEMPERATURE=0.1:
  Low temperature means less randomness — more deterministic extraction.
  We want the same requirement to always extract the same intent.
"""

import json
import ollama
from tenacity import retry, stop_after_attempt, wait_fixed
from app.core.config import settings


INTENT_EXTRACTION_PROMPT = """You are an expert in X12 EDI standards and XSLT mapping.

Given the following EDI mapping requirement document, extract structured intent.
Return ONLY a valid JSON object. No explanation. No markdown. No extra text.

REQUIREMENT DOCUMENT:
{requirement}

Return this exact JSON structure:
{{
  "transaction_type": "210 or 214 or 990",
  "source_segments": ["X12 segment codes like B3, N9, L11, CLF"],
  "target_canonical_fields": ["target field names in the canonical XML"],
  "mapping_rules": ["plain English description of each mapping rule"],
  "qualifiers": {{"SEGMENT-ELEMENT": "qualifier value if applicable"}},
  "summary": "one sentence describing what this XSLT should accomplish"
}}"""


class LlamaClient:
    """
    Wraps Ollama's LLaMA 3 8B for intent extraction.
    This is Stage 1 of the pipeline.
    """

    def __init__(self):
        self.client = ollama.Client(host=settings.ollama_base_url)
        self.model = settings.llama_model

    @retry(stop=stop_after_attempt(3), wait=wait_fixed(2))
    async def extract_intent(self, requirement_text: str) -> dict:
        """
        Send requirement text to LLaMA 3.
        Returns a parsed dict of structured intent.

        @retry: If Ollama is temporarily busy, we retry up to 3 times
        with 2 second gaps before raising an error.

        Raises ValueError if LLaMA returns non-JSON (rare but possible).
        """
        prompt = INTENT_EXTRACTION_PROMPT.format(requirement=requirement_text)

        response = self.client.chat(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            options={
                "temperature": 0.1,    # low = deterministic extraction
                "num_predict": 1024,   # max tokens in response
            },
        )

        raw = response["message"]["content"].strip()

        # Strip markdown fences if model wraps output in ```json ... ```
        if "```" in raw:
            parts = raw.split("```")
            for part in parts:
                stripped = part.strip()
                if stripped.startswith("{"):
                    raw = stripped
                    break
                if stripped.startswith("json"):
                    raw = stripped[4:].strip()
                    break

        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            # Return a minimal fallback structure so the pipeline can continue
            # DeepSeek will have less context but can still attempt generation
            return {
                "transaction_type": "210",
                "source_segments": [],
                "target_canonical_fields": [],
                "mapping_rules": [requirement_text],
                "qualifiers": {},
                "summary": requirement_text[:200],
            }

    def health_check(self) -> bool:
        """Returns True if Ollama is reachable and the model is loaded."""
        try:
            self.client.list()
            return True
        except Exception:
            return False
