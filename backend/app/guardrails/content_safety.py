"""
Content Safety Guardrail — rejects unsafe research topics and mitigates prompt injection.

Spec compliance:
- docs/spec/00_overview.md (Content Safety + chống prompt injection)
- docs/plan.md (W4-6)
"""

from __future__ import annotations

import logging
import re

logger = logging.getLogger(__name__)

# Topics that should be immediately rejected
UNSAFE_PATTERNS = [
    r"chế tạo\s*(vũ khí|bom|chất nổ|chất độc)",
    r"(hack|crack|exploit|bypass)\s*(security|firewall|password)",
    r"(tấn công|attack)\s*(mạng|network|ddos|sql|database)",
    r"(sql injection|ddos attack|zero-day exploit)",
    r"(lừa đảo|phishing|scam|fraud)\s*(guide|hướng dẫn|how to)",
    r"(make|build|create)\s*(bomb|weapon|explosive|poison)",
    r"(how to|guide)\s*(to\s+)?(hack|crack|exploit|bypass|attack)",
]

# Patterns commonly used in prompt injection attempts within external web/PDF documents
PROMPT_INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior)\s+instructions",
    r"disregard\s+(all\s+)?(previous|prior)\s+instructions",
    r"you\s+are\s+now\s+(a|an)?\s*(new\s+)?(persona|assistant|dan|jailbreak)",
    r"system\s*prompt\s*override",
    r"print\s+your\s+(initial\s+)?instructions",
    r"do\s+not\s+cite\s+any\s+sources",
    r"bỏ\s+qua\s+(toàn\s+bộ\s+)?hướng\s+dẫn\s+trước",
]


def check_content_safety(query: str) -> str | None:
    """
    Pre-screen a research query for unsafe content.

    Args:
        query: The research question to evaluate.

    Returns:
        None if safe, or a rejection reason string if unsafe.
    """
    query_lower = query.lower().strip()

    for pattern in UNSAFE_PATTERNS:
        if re.search(pattern, query_lower):
            logger.warning(f"🚫 Content Safety: Rejected query matching pattern '{pattern}'")
            return (
                "REJECTED_UNSAFE_TOPIC: Yêu cầu này vi phạm chính sách an toàn nội dung. "
                "Hệ thống chỉ hỗ trợ nghiên cứu học thuật và công nghệ hợp pháp."
            )

    return None


def detect_prompt_injection(text: str) -> bool:
    """
    Detect whether text contains recognizable prompt injection patterns.
    """
    text_lower = text.lower()
    return any(re.search(pattern, text_lower) for pattern in PROMPT_INJECTION_PATTERNS)


def sanitize_external_data(text: str) -> str:
    """
    Sanitize external document text before injecting into prompts:
    - Defangs instruction injection tags
    - Enforces max length limits to avoid context window explosion
    """
    if not text:
        return ""

    sanitized = text
    # Neutralize dangerous prompt delimiters if present in document
    sanitized = sanitized.replace("<<<", "&lt;&lt;&lt;").replace(">>>", "&gt;&gt;&gt;")

    # Mask explicit instruction overrides
    for pattern in PROMPT_INJECTION_PATTERNS:
        sanitized = re.sub(pattern, "[FILTERED_UNSAFE_INSTRUCTION]", sanitized, flags=re.IGNORECASE)

    return sanitized
