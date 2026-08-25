import { Controller, Post, Body, BadRequestException, Get, Delete } from '@nestjs/common';
import { EmbeddingsService } from './embeddings.service';

@Controller('embeddings')
export class EmbeddingsController {
  constructor(private readonly embeddingsService: EmbeddingsService) {}

  @Post('generate')
  async generate(@Body() body: { text?: string }) {
    if (!body.text || typeof body.text !== 'string' || body.text.trim().length === 0) {
      throw new BadRequestException('Field "text" is required and cannot be empty.');
    }

    const vector = await this.embeddingsService.generateEmbedding(body.text.trim());

    return {
      success: true,
      model: process.env.OLLAMA_EMBEDDING_MODEL ?? 'nomic-embed-text',
      dimensions: vector.length,
      sampleVector: vector.slice(0, 5),
      fullVector: vector,
    };
  }

  @Get('cache/stats')
  getCacheStats() {
    return { success: true, stats: this.embeddingsService.getCacheStats() };
  }

  @Delete('cache')
  clearCache() {
    this.embeddingsService.clearCache();
    return { success: true, message: 'Embedding cache cleared successfully.' };
  }
}
