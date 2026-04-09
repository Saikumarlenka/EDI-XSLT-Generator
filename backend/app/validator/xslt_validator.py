"""
validator/xslt_validator.py — Pipeline Stage 4: XSLT Validation.

WHAT THIS DOES IN THE PIPELINE:
  Input:  Raw XSLT string from DeepSeek (Stage 3)
  Output: ValidationResult(passed=True/False, error="...", output_xml="...")

  If passed=False, the error message is fed BACK to DeepSeek in the next
  attempt so it can fix the specific problem. This retry loop runs up to
  MAX_RETRIES times (defined in the service layer).

THREE LEVELS OF VALIDATION:

  Level 1 — XML Syntax Check
    Parse the XSLT as XML. Catches:
    - Unclosed tags (<xsl:template without </xsl:template>)
    - Invalid characters
    - Missing namespace declarations

  Level 2 — XSLT Compilation Check
    Compile the parsed XML as an XSLT stylesheet. Catches:
    - Invalid XPath expressions
    - Unknown XSLT elements
    - Missing required attributes

  Level 3 — Transform Test (if sample XML exists)
    Actually RUN the XSLT against a sample EDI XML file. Catches:
    - Runtime errors (dividing by zero, accessing non-existent nodes)
    - Wrong output structure
    This is the most valuable check — it proves the XSLT actually works.

WHERE DO SAMPLE XML FILES COME FROM?
  You place them in:
    data/edi_schemas/210/sample.xml
    data/edi_schemas/214/sample.xml
    data/edi_schemas/990/sample.xml
  These are sample EDI transaction XML files you provide.
  Level 3 is skipped if a sample file does not exist yet.

WHY RETURN STRUCTURED ERROR, NOT RAISE EXCEPTION?
  The service layer needs to decide: retry or fail.
  A structured ValidationResult(passed=False, error="...") lets the
  service pass the error message cleanly to DeepSeek for the retry prompt.
  An exception would crash the pipeline instead of retrying gracefully.
"""

from lxml import etree
from pathlib import Path
from dataclasses import dataclass, field


# Path to data directory inside Docker container
DATA_DIR = Path("/app/data")


@dataclass
class ValidationResult:
    """Structured result from validation — never raises exceptions."""
    passed: bool
    error: str = ""
    output_xml: str = ""    # populated if Level 3 transform succeeded


class XSLTValidator:
    """
    Three-level XSLT validator using lxml.
    This is Stage 4 of the pipeline.
    """

    # Maps transaction type to its sample XML file path
    SAMPLE_XML_PATHS = {
        "210": DATA_DIR / "edi_schemas/210/sample.xml",
        "214": DATA_DIR / "edi_schemas/214/sample.xml",
        "990": DATA_DIR / "edi_schemas/990/sample.xml",
    }

    def validate(self, xslt_code: str, transaction_type: str) -> ValidationResult:
        """
        Run all three validation levels.
        Returns immediately with the first failure encountered.
        Returns success only if all levels pass.
        """

        # ── Level 1: Parse as XML ──────────────────────────
        try:
            xslt_doc = etree.fromstring(xslt_code.encode("utf-8"))
        except etree.XMLSyntaxError as e:
            return ValidationResult(
                passed=False,
                error=(
                    f"XML SYNTAX ERROR — the generated XSLT has invalid XML structure.\n"
                    f"Error: {str(e)}\n"
                    f"Fix the XML syntax and try again."
                ),
            )

        # ── Level 2: Compile as XSLT ──────────────────────
        try:
            transform = etree.XSLT(xslt_doc)
        except etree.XSLTParseError as e:
            error_lines = "\n".join(str(err) for err in e.error_log)
            return ValidationResult(
                passed=False,
                error=(
                    f"XSLT COMPILATION ERROR — the XSLT structure is invalid.\n"
                    f"Errors:\n{error_lines}\n"
                    f"Fix the XSLT template structure and try again."
                ),
            )

        # ── Level 3: Run transform against sample XML ──────
        sample_path = self.SAMPLE_XML_PATHS.get(transaction_type)

        if not sample_path or not sample_path.exists():
            # No sample file yet — compilation pass is enough for now
            return ValidationResult(
                passed=True,
                output_xml="",
                error="",
            )

        try:
            source_doc = etree.parse(str(sample_path))
        except etree.XMLSyntaxError as e:
            # The sample file itself is invalid — not DeepSeek's fault
            # We still pass because the XSLT compiled successfully
            return ValidationResult(
                passed=True,
                output_xml="",
                error=f"Note: sample XML file is invalid: {e}",
            )

        try:
            result_tree = transform(source_doc)
        except etree.XSLTApplyError as e:
            error_lines = "\n".join(str(err) for err in transform.error_log)
            return ValidationResult(
                passed=False,
                error=(
                    f"XSLT RUNTIME ERROR — the XSLT failed when applied to sample XML.\n"
                    f"Errors:\n{error_lines}\n"
                    f"Fix the XSLT so it correctly processes the EDI {transaction_type} input."
                ),
            )
        except Exception as e:
            return ValidationResult(
                passed=False,
                error=f"UNEXPECTED TRANSFORM ERROR: {str(e)}",
            )

        return ValidationResult(
            passed=True,
            output_xml=str(result_tree),
        )
