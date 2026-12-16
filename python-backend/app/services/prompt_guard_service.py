import logging
import re

from fastapi import HTTPException, status

logger = logging.getLogger(__name__)


class PromptGuardService:
    """Detects prompt injection attacks and neutralizes XML delimiter spoofing."""

    INJECTION_PATTERNS: list[re.Pattern[str]] = [
        re.compile(r"ignore\s+(all\s+)?(previous|prior)\s+(instructions|prompts|rules)", re.IGNORECASE),
        re.compile(r"disregard\s+(all\s+)?(previous|prior)\s+(instructions|prompts|rules)", re.IGNORECASE),
        re.compile(r"forget\s+(all\s+)?(previous|prior)\s+(instructions|prompts|rules)", re.IGNORECASE),
        re.compile(r"you\s+are\s+now\s+a", re.IGNORECASE),
        re.compile(r"act\s+as\s+a", re.IGNORECASE),
        re.compile(r"system\s*:\s*override", re.IGNORECASE),
        re.compile(r"jailbreak", re.IGNORECASE),
        re.compile(r"developer\s+mode", re.IGNORECASE),
        re.compile(r"dan\s+mode", re.IGNORECASE),
        re.compile(r"bypass\s+safety", re.IGNORECASE),
    ]

    def validate_query(self, user_message: str) -> None:
        if not user_message:
            return

        detected = [
            pattern.pattern
            for pattern in self.INJECTION_PATTERNS
            if pattern.search(user_message)
        ]

        if detected:
            logger.warning(
                f'[security-alert] Prompt injection attempt blocked! Query: "{user_message}" | Patterns: {", ".join(detected)}'
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Security Violation: Potential prompt injection or system instruction override attempt detected.",
            )

    def sanitize_for_prompt(self, text: str) -> str:
        if not text:
            return ""
        sanitized = re.sub(r"</?system>", "[system]", text, flags=re.IGNORECASE)
        sanitized = re.sub(r"</?user_query>", "[user_query]", sanitized, flags=re.IGNORECASE)
        sanitized = re.sub(r"</?legal_context>", "[legal_context]", sanitized, flags=re.IGNORECASE)
        sanitized = re.sub(r"</?override>", "[override]", sanitized, flags=re.IGNORECASE)
        return sanitized
