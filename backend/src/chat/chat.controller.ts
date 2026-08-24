import {
  Body,
  Controller,
  Delete,
  Get,
  HttpCode,
  Param,
  Post,
  Query,
  Sse,
} from '@nestjs/common';
import { Observable } from 'rxjs';
import { MemoryService } from '../memory/memory.service';
import { ChatService } from './chat.service';

/**
 * ChatController exposes endpoints for:
 *  - POST /chat                   → full response (Phase 2)
 *  - GET  /chat/stream            → basic SSE streaming (Phase 3)
 *  - GET  /chat/rag/stream        → RAG SSE streaming with memory (Phase 10 & 12)
 *  - DELETE /chat/sessions/:id    → clear session memory (Phase 12)
 *  - GET  /chat/sessions          → inspect active sessions (Phase 12)
 */
@Controller('chat')
export class ChatController {
  constructor(
    private readonly chatService: ChatService,
    private readonly memoryService: MemoryService,
  ) {}

  // ── Phase 2: Full response ─────────────────────────────────────────────────
  @Post()
  @HttpCode(200)
  async chat(@Body() body: { message: string }): Promise<{ reply: string }> {
    const reply = await this.chatService.chat(body.message);
    return { reply };
  }

  // ── Phase 3: Streaming SSE response ───────────────────────────────────────
  /**
   * @Sse() tells NestJS to set the response headers:
   *   Content-Type: text/event-stream
   *   Cache-Control: no-cache
   *   Connection: keep-alive
   *
   * It then subscribes to the returned Observable and writes each emitted
   * value to the response as:  data: <JSON.stringify(value.data)>\n\n
   *
   * The browser's EventSource auto-reconnects on network errors.
   * We don't want that here (it would restart the generation), so the
   * frontend closes the EventSource when it receives [DONE].
   */
  @Sse('stream')
  stream(@Query('message') message: string): Observable<MessageEvent> {
    return this.chatService.streamChat(message);
  }

  // ── Phase 10 & 12: RAG Streaming SSE response with Session Memory ─────────
  /**
   * GET /chat/rag/stream?message=...&documentId=...&sessionId=...
   * Performs RAG: Vector search in Qdrant ➔ Memory Context ➔ Token Streaming
   */
  @Sse('rag/stream')
  streamRag(
    @Query('message') message: string,
    @Query('documentId') documentId?: string,
    @Query('sessionId') sessionId?: string,
  ): Observable<MessageEvent> {
    return this.chatService.streamRagChat(message, documentId, sessionId);
  }

  // ── Phase 12: Session Memory Management Endpoints ─────────────────────────
  @Delete('sessions/:sessionId')
  @HttpCode(200)
  clearSession(@Param('sessionId') sessionId: string) {
    this.memoryService.clearSession(sessionId);
    return { success: true, message: `Session ${sessionId} cleared successfully` };
  }

  @Get('sessions')
  getSessions() {
    return { sessions: this.memoryService.getSessionsInfo() };
  }
}
