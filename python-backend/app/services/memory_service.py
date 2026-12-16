import logging
from datetime import datetime, timezone

from app.schemas.chat import OllamaMessage, SessionInfo

logger = logging.getLogger(__name__)


class MemoryService:
    """In-memory sliding window conversation history keyed by sessionId."""

    def __init__(self, max_messages_per_session: int = 10) -> None:
        self._sessions: dict[str, list[OllamaMessage]] = {}
        self._max_messages_per_session = max_messages_per_session

    def get_history(self, session_id: str) -> list[OllamaMessage]:
        return list(self._sessions.get(session_id, []))

    def add_message(self, session_id: str, message: OllamaMessage) -> None:
        if not session_id:
            return

        history = self._sessions.get(session_id, [])
        history.append(message)

        if len(history) > self._max_messages_per_session:
            trimmed = history[-self._max_messages_per_session :]
            self._sessions[session_id] = trimmed
            logger.info(
                f'[memory] trimmed session "{session_id}" to {len(trimmed)} messages'
            )
        else:
            self._sessions[session_id] = history

    def clear_session(self, session_id: str) -> None:
        existed = self._sessions.pop(session_id, None) is not None
        if existed:
            logger.info(f'[memory] cleared conversation session "{session_id}"')

    def get_sessions_info(self) -> list[SessionInfo]:
        now_iso = datetime.now(timezone.utc).isoformat()
        return [
            SessionInfo(
                sessionId=session_id,
                messageCount=len(messages),
                lastUpdated=now_iso,
            )
            for session_id, messages in self._sessions.items()
        ]
