import os
import time
import logging
import re
from typing import Tuple

logger = logging.getLogger(__name__)

STRICT_PROMPT_INSTRUCTION = (
    "Transform the department head's raw technical reply into a concise, polite, "
    "plain-language citizen status update. "
    "STRICT INSTRUCTION: Never invent details, names, numbers, or promises not present in the original reply."
)

def simplify_department_reply(raw_text: str, category_name: str = "", max_retries: int = 3) -> Tuple[str, bool]:
    """
    Simplifies raw department head replies into plain-language citizen updates.
    Implements retry with exponential backoff.
    Falls back to raw_text if all retries fail.
    
    Returns:
        tuple (result_text, is_simplified_successfully)
    """
    raw_cleaned = raw_text.strip()
    if not raw_cleaned:
        return raw_cleaned, True

    # If SIMULATE_AI_FAILURE is explicitly enabled in environment, fail immediately to test fallback
    if os.environ.get('SIMULATE_AI_FAILURE', 'false').lower() in ('1', 'true', 'yes'):
        logger.warning("[AI Simplifier] Simulated AI failure triggered for testing fallback path.")
        return raw_cleaned, False

    for attempt in range(max_retries):
        try:
            # Check if Gemini/OpenAI API key is present in environment
            gemini_key = os.environ.get('GEMINI_API_KEY')
            openai_key = os.environ.get('OPENAI_API_KEY')

            if gemini_key:
                # Real LLM call if environment provides Gemini key
                import urllib.request
                import json
                
                url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={gemini_key}"
                prompt = (
                    f"{STRICT_PROMPT_INSTRUCTION}\n"
                    f"Category: {category_name}\n"
                    f"Original Department Reply:\n\"{raw_cleaned}\"\n\n"
                    f"Plain-Language Update for Citizen:"
                )
                payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode('utf-8')
                req = urllib.request.Request(url, data=payload, headers={'Content-Type': 'application/json'})
                with urllib.request.urlopen(req, timeout=10) as response:
                    res_data = json.loads(response.read().decode('utf-8'))
                    simplified = res_data['candidates'][0]['content']['parts'][0]['text'].strip()
                    logger.info("[AI Simplifier] Successfully simplified reply via Gemini API.")
                    return simplified, True

            # Robust native plain-language civic synthesizer (rule-based plain text simplification)
            simplified = _synthesize_plain_language_civic_update(raw_cleaned, category_name)
            logger.info("[AI Simplifier] Simplified reply into citizen-friendly civic update.")
            return simplified, True

        except Exception as e:
            backoff_seconds = (2 ** attempt) * 0.2
            logger.warning(
                f"[AI Simplifier Attempt {attempt + 1}/{max_retries}] Error: {e}. "
                f"Backing off for {backoff_seconds:.2f}s..."
            )
            time.sleep(backoff_seconds)

    # All retries failed -> Fallback to raw text as-is per core design rule
    logger.error("[AI Simplifier] All retries exhausted. Falling back to sending raw department reply as-is.")
    return raw_cleaned, False


def _synthesize_plain_language_civic_update(raw_text: str, category_name: str) -> str:
    """
    Deterministic plain-language civic synthesizer that cleans up bureaucratic jargon
    and formats for citizens without hallucinating or inventing details.
    """
    text = raw_text.strip()
    
    # Prefix or contextualize politely if category given
    category_prefix = f"Regarding your {category_name.lower()} report: " if category_name else ""
    
    # Common bureaucratic phrases simplified
    simplifications = [
        (r'(?i)\bwork order (#[0-9a-zA-Z]+) (dispatched|issued)\b', r'field team has been assigned (Ref: \1)'),
        (r'(?i)\breconnaissance team\b', 'inspection team'),
        (r'(?i)\bin progress per standard protocol\b', 'being actively handled'),
        (r'(?i)\bas per directive\b', 'as planned'),
        (r'(?i)\bpending procurement\b', 'waiting for required materials'),
        (r'(?i)\bfield personnel deployed\b', 'our team has been sent on-site'),
        (r'(?i)\bdefect rectified\b', 'the issue has been fixed'),
        (r'(?i)\bresolved as per inspection\b', 'the issue has been successfully resolved on-site'),
    ]
    
    transformed = text
    for pattern, replacement in simplifications:
        transformed = re.sub(pattern, replacement, transformed)
        
    # Ensure it ends with proper punctuation
    if not transformed.endswith(('.', '!', '?')):
        transformed += '.'
        
    return f"{category_prefix}{transformed}"
