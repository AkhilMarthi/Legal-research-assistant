import { Controller, Get, Post, Body, BadRequestException } from '@nestjs/common';
import { EmbeddingsService } from '../embeddings/embeddings.service';
import { VectorStoreService } from './vector-store.service';

export interface SearchDto {
  query: string;
  limit?: number;
  documentId?: string;
}

@Controller('vector-store')
export class VectorStoreController {
  constructor(
    private readonly vectorStoreService: VectorStoreService,
    private readonly embeddingsService: EmbeddingsService,
  ) {}

  @Get('info')
  async getInfo() {
    return this.vectorStoreService.getCollectionInfo();
  }

  @Post('search')
  async search(@Body() body: SearchDto) {
    if (!body.query || typeof body.query !== 'string' || body.query.trim().length === 0) {
      throw new BadRequestException('Field "query" is required and cannot be empty.');
    }

    const limit = body.limit && body.limit > 0 ? body.limit : 4;
    const query = body.query.trim();

    // 1. Convert user's search string into a 768D Query Vector via Ollama
    const queryVector = await this.embeddingsService.generateEmbedding(query);

    // 2. Perform Cosine Similarity Search in Qdrant Vector DB
    const results = await this.vectorStoreService.searchSimilar(
      queryVector,
      limit,
      body.documentId,
    );

    return {
      success: true,
      query,
      resultsCount: results.length,
      results,
    };
  }
}
