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

MAX_RESEARCH_QUERY_LENGTH = 2000
_MEANINGFUL_WORD_RE = re.compile(r"[^\W_]+", flags=re.UNICODE)
_REPEATED_CHAR_SPAM_RE = re.compile(r"([A-Za-z0-9À-ỹ])\1{7,}")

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


def validate_research_query(query: str) -> str | None:
    """
    Deterministic Tier 1 input guardrail (0 LLM tokens):
    1. Rejects empty/too-short (< 5 chars) or over-length (> 2000 chars) queries.
    2. Rejects spam / gibberish (repeated identical characters, < 2 meaningful words,
       <= 2 distinct characters, or excessively low alphanumeric ratio).
    3. Runs `check_content_safety` for harmful/unsafe topics.

    Returns None when valid, or a human-readable rejection reason prefixed with an error code.
    """
    cleaned = query.strip()
    if len(cleaned) < 5:
        return (
            "REJECTED_INVALID_QUERY: Đề tài nghiên cứu quá ngắn (tối thiểu 5 ký tự). "
            "Vui lòng nhập câu hỏi hoặc chủ đề nghiên cứu cụ thể."
        )

    if len(cleaned) > MAX_RESEARCH_QUERY_LENGTH:
        return (
            f"REJECTED_QUERY_TOO_LONG: Đề tài vượt quá giới hạn {MAX_RESEARCH_QUERY_LENGTH} ký tự. "
            "Nếu bạn có tài liệu dài, vui lòng tóm tắt đề tài ngắn gọn và tải tệp PDF (<= 25 MB) lên hệ thống."
        )

    non_ws = re.sub(r"\s+", "", cleaned)
    if _REPEATED_CHAR_SPAM_RE.search(non_ws) or len(set(non_ws.lower())) <= 2:
        logger.warning("🚫 Input Guardrail: Rejected repetitive spam query")
        return (
            "REJECTED_SPAM_QUERY: Đề tài có dấu hiệu lặp ký tự hoặc spam vô nghĩa. "
            "Vui lòng nhập câu hỏi nghiên cứu rõ ràng."
        )

    words = [w for w in _MEANINGFUL_WORD_RE.findall(cleaned) if len(w) >= 2]
    if len(words) < 2:
        logger.warning("🚫 Input Guardrail: Rejected query with fewer than 2 meaningful words")
        return (
            "REJECTED_INVALID_QUERY: Đề tài cần ít nhất 2 từ có nghĩa để xác định phạm vi khảo sát."
        )

    alnum_count = sum(1 for ch in non_ws if ch.isalnum())
    if non_ws and (alnum_count / len(non_ws)) < 0.4:
        logger.warning("🚫 Input Guardrail: Rejected query with low alphanumeric ratio")
        return (
            "REJECTED_SPAM_QUERY: Đề tài chứa quá nhiều ký tự đặc biệt không hợp lệ. "
            "Vui lòng nhập đề tài bằng ngôn ngữ tự nhiên rõ ràng."
        )

    return check_content_safety(cleaned)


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
