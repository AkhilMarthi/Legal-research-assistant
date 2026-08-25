import { Injectable, Logger, ServiceUnavailableException } from '@nestjs/common';
import { createHash } from 'crypto';

export interface EmbeddingResponse {
  embedding: number[];
  dimensions: number;
}

export interface CacheStats {
  size: number;
  hits: number;
  misses: number;
  hitRatePercent: number;
  estimatedMemorySaved: string;
}

@Injectable()
export class EmbeddingsService {
  private readonly logger = new Logger(EmbeddingsService.name);

  private readonly ollamaBaseUrl =
    process.env.OLLAMA_BASE_URL ?? 'http://ollama:11434';
  private readonly embeddingModel =
    process.env.OLLAMA_EMBEDDING_MODEL ?? 'nomic-embed-text';

  // In-Memory SHA-256 Embedding Cache (Phase 15)
  private readonly cache = new Map<string, number[]>();
  private cacheHits = 0;
  private cacheMisses = 0;

  /**
   * Generates a vector embedding with SHA-256 content caching.
   *
   * @param text The plain text string
   * @returns Promise<number[]> Array of 768 float values
   */
  async generateEmbedding(text: string): Promise<number[]> {
    const hashKey = createHash('sha256').update(text).digest('hex');

    // Phase 15: Cache Lookup
    if (this.cache.has(hashKey)) {
      this.cacheHits++;
      const total = this.cacheHits + this.cacheMisses;
      const hitRate = ((this.cacheHits / total) * 100).toFixed(1);
      this.logger.log(
        `[cache-hit] SHA256:${hashKey.substring(0, 8)} (0ms latency | hit rate: ${hitRate}%)`,
      );
      return this.cache.get(hashKey)!;
    }

    const startTime = Date.now();
    this.logger.log(
      `[cache-miss] generating vector via ${this.embeddingModel} (text length: ${text.length} chars)`,
    );

    let response: Response;
    try {
      response = await fetch(`${this.ollamaBaseUrl}/api/embeddings`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model: this.embeddingModel,
          prompt: text,
        }),
        signal: AbortSignal.timeout(30_000),
      });
    } catch (err) {
      this.logger.error('Ollama embedding service unreachable', err);
      throw new ServiceUnavailableException('Could not reach Ollama embedding model.');
    }

    if (!response.ok) {
      const errorText = await response.text();
      this.logger.error(
        `Ollama embedding error status ${response.status}: ${errorText}`,
      );
      throw new ServiceUnavailableException('Ollama returned an error generating embeddings.');
    }

    const data = (await response.json()) as { embedding: number[] };

    if (!data.embedding || !Array.isArray(data.embedding)) {
      throw new ServiceUnavailableException(
        'Invalid response format received from Ollama embedding service.',
      );
    }

    const latency = Date.now() - startTime;
    this.cacheMisses++;
    this.cache.set(hashKey, data.embedding);

    this.logger.log(
      `[cache-store] cached ${data.embedding.length}D vector for SHA256:${hashKey.substring(0, 8)} (${latency}ms)`,
    );
    return data.embedding;
  }

  /**
   * Generates vector embeddings for an array of text chunks using parallel worker pool & cache.
   */
  async generateBatchEmbeddings(texts: string[], concurrency = 5): Promise<number[][]> {
    this.logger.log(
      `[embedding-batch] processing ${texts.length} chunks with concurrency limit ${concurrency}`,
    );
    const results: number[][] = new Array(texts.length);

    let currentIndex = 0;
    const worker = async () => {
      while (currentIndex < texts.length) {
        const index = currentIndex++;
        results[index] = await this.generateEmbedding(texts[index]);
        if ((index + 1) % 50 === 0 || index === texts.length - 1) {
          this.logger.log(
            `[embedding-batch] progress: ${index + 1}/${texts.length} vectors generated`,
          );
        }
      }
    };

    const workers = Array.from({ length: Math.min(concurrency, texts.length) }, () => worker());
    await Promise.all(workers);

    return results;
  }

  /**
   * Returns cache metrics (size, hits, misses, hit rate).
   */
  getCacheStats(): CacheStats {
    const total = this.cacheHits + this.cacheMisses;
    const hitRatePercent = total > 0 ? Number(((this.cacheHits / total) * 100).toFixed(1)) : 0;
    const estimatedMemoryKB = (this.cache.size * 768 * 4) / 1024; // 768 floats (4 bytes each)

    return {
      size: this.cache.size,
      hits: this.cacheHits,
      misses: this.cacheMisses,
      hitRatePercent,
      estimatedMemorySaved: `${estimatedMemoryKB.toFixed(1)} KB`,
    };
  }

  /**
   * Invalidates embedding cache.
   */
  clearCache(): void {
    const prevSize = this.cache.size;
    this.cache.clear();
    this.logger.log(`[cache-cleared] purged ${prevSize} cached embedding vectors`);
  }
}

