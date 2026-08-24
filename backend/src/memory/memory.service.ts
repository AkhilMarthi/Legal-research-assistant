import { Injectable, Logger } from '@nestjs/common';

export interface OllamaMessage {
  role: 'system' | 'user' | 'assistant';
  content: string;
}

@Injectable()
export class MemoryService {
  private readonly logger = new Logger(MemoryService.name);
  private readonly sessions = new Map<string, OllamaMessage[]>();
  
  // Keep the last 10 messages (5 conversation turns) per session
  private readonly maxMessagesPerSession = 10;

  /**
   * Retrieves conversation history for a session ID.
   */
  getHistory(sessionId: string): OllamaMessage[] {
    return this.sessions.get(sessionId) ?? [];
  }

  /**
   * Appends a message to a session's history and trims to max buffer size.
   */
  addMessage(sessionId: string, message: OllamaMessage): void {
    if (!sessionId) return;

    const history = this.getHistory(sessionId);
    history.push(message);

    // Sliding window buffer: keep only the last maxMessagesPerSession
    if (history.length > this.maxMessagesPerSession) {
      const trimmed = history.slice(-this.maxMessagesPerSession);
      this.sessions.set(sessionId, trimmed);
      this.logger.log(`[memory] trimmed session "${sessionId}" to ${trimmed.length} messages`);
    } else {
      this.sessions.set(sessionId, history);
    }
  }

  /**
   * Clears all stored conversation history for a specific session ID.
   */
  clearSession(sessionId: string): void {
    const existed = this.sessions.delete(sessionId);
    if (existed) {
      this.logger.log(`[memory] cleared conversation session "${sessionId}"`);
    }
  }

  /**
   * Debug helper: returns session metadata across the application.
   */
  getSessionsInfo() {
    return Array.from(this.sessions.entries()).map(([sessionId, messages]) => ({
      sessionId,
      messageCount: messages.length,
      lastUpdated: new Date().toISOString(),
    }));
  }
}
