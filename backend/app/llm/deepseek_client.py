"""
llm/deepseek_client.py — Pipeline Stage 3: XSLT Code Generation.

WHAT THIS DOES IN THE PIPELINE:
  Input:
    - intent dict from LLaMA (Stage 1) — structured mapping rules
    - rag_context string from ChromaDB (Stage 2) — similar past XSLTs
    - transaction_type — "210", "214", or "990"
    - validation_error — error from lxml if this is a retry attempt

  Output: A complete, syntactically valid XSLT 1.0 stylesheet string.

WHY DEEPSEEK-CODER SPECIFICALLY?
  General LLMs (like LLaMA 3) can write XSLT but make frequent syntax
  errors. DeepSeek-Coder-V2 is trained on millions of code files and
  understands XML namespaces, XSLT template matching, and xpath syntax.

THE RETRY LOOP:
  If lxml validation (Stage 4) fails, this function is called AGAIN
  with the validation_error included in the prompt. DeepSeek then knows
  exactly what it got wrong and can fix it. This loop runs up to 3 times.

TEMPERATURE=0.05:
  Extremely low temperature for code generation.
  We want the most deterministic, correct code possible.
  High temperature would produce creative but broken XSLT.

num_ctx=8192:
  Large context window because:
    - The RAG examples can be 2000+ tokens
    - The intent JSON adds another 500 tokens
    - The generated XSLT itself can be 3000+ tokens
"""

import json
import ollama
from tenacity import retry, stop_after_attempt, wait_fixed
from app.core.config import settings


XSLT_GENERATION_PROMPT = """You are an XSLT 1.0 expert specializing in X12 EDI to canonical XML mapping.

## Your Task
Generate a complete, valid XSLT 1.0 stylesheet that transforms EDI {transaction_type} 
XML into the canonical schema format.

## Structured Mapping Intent (from requirements analysis)
{intent_json}

## Retrieved Similar Examples from Knowledge Base
Use these as style and structure reference — adapt them to the new requirements above:

{rag_context}

## Previous Validation Error (only present on retry attempts)
{validation_error}

## Strict Rules
1. Output ONLY the XSLT code. No explanation text. No markdown fences.
2. Start with: <?xml version="1.0" encoding="UTF-8"?>
3. Use XSLT 1.0 only — xsl:stylesheet version="1.0"
4. Declare namespace: xmlns:xsl="http://www.w3.org/1999/XSL/Transform"
5. Handle every segment listed in source_segments
6. Apply every rule listed in mapping_rules
7. Match qualifier values from the qualifiers map exactly
8. Add XML comments explaining each mapping section
9. Include an xsl:template match="/" as the root template
10. If previous validation error exists, fix THAT specific error first

Generate the XSLT stylesheet now:"""


class DeepSeekClient:
    """
    Wraps Ollama's DeepSeek-Coder-V2 for XSLT code generation.
    This is Stage 3 of the pipeline.
    """

    def __init__(self):
        self.client = ollama.Client(host=settings.ollama_base_url)
        self.model = settings.deepseek_model

    @retry(stop=stop_after_attempt(2), wait=wait_fixed(3))
    async def generate_xslt(
        self,
        intent: dict,
        rag_context: str,
        transaction_type: str,
        validation_error: str = "",
    ) -> str:
        """
        Generate XSLT from structured intent + RAG context.

        Parameters:
          intent           — structured dict from LLaMA Stage 1
          rag_context      — formatted string of similar XSLTs from ChromaDB Stage 2
          transaction_type — "210", "214", or "990"
          validation_error — lxml error from previous attempt (empty on first try)

        Returns the raw XSLT string (not yet validated).
        """
        prompt = XSLT_GENERATION_PROMPT.format(
            transaction_type=transaction_type,
            intent_json=json.dumps(intent, indent=2),
            rag_context=rag_context if rag_context else "No similar examples in knowledge base yet.",
            validation_error=validation_error if validation_error else "None — this is the first attempt.",
        )

        response = self.client.chat(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            options={
                "temperature": 0.05,   # near-deterministic for code
                "num_predict": 4096,   # XSLT can be long
                "num_ctx": 8192,       # large context for RAG examples
            },
        )

        raw = response["message"]["content"].strip()

        # Strip markdown fences — model sometimes wraps in ```xml
        if "```" in raw:
            parts = raw.split("```")
            for part in parts:
                stripped = part.strip()
                if stripped.startswith("<?xml") or stripped.startswith("<xsl:"):
                    raw = stripped
                    break
                if stripped.startswith("xml\n") or stripped.startswith("xslt\n"):
                    raw = stripped.split("\n", 1)[1].strip()
                    break

        # Ensure it starts with XML declaration
        if not raw.startswith("<?xml") and "<xsl:stylesheet" in raw:
            raw = '<?xml version="1.0" encoding="UTF-8"?>\n' + raw

        return raw

    def health_check(self) -> bool:
        """Returns True if Ollama is reachable."""
        try:
            self.client.list()
            return True
        except Exception:
            return False
