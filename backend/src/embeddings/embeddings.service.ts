import { Injectable, Logger, ServiceUnavailableException } from '@nestjs/common';

export interface EmbeddingResponse {
  embedding: number[];
  dimensions: number;
}

@Injectable()
export class EmbeddingsService {
  private readonly logger = new Logger(EmbeddingsService.name);

  private readonly ollamaBaseUrl =
    process.env.OLLAMA_BASE_URL ?? 'http://ollama:11434';
  private readonly embeddingModel =
    process.env.OLLAMA_EMBEDDING_MODEL ?? 'nomic-embed-text';

  /**
   * Generates a vector embedding for a single text string using Ollama's nomic-embed-text model.
   *
   * @param text The plain text string (e.g. legal chunk or user query)
   * @returns Promise<number[]> Array of 768 float values representing semantic coordinates
   */
  async generateEmbedding(text: string): Promise<number[]> {
    this.logger.log(
      `[embedding] generating vector via ${this.embeddingModel} (text length: ${text.length} chars)`,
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

    this.logger.log(
      `[embedding] generated ${data.embedding.length}-dimensional vector successfully`,
    );
    return data.embedding;
  }

  /**
   * Generates vector embeddings for an array of text chunks sequentially.
   *
   * @param texts Array of string chunks
   * @returns Promise<number[][]> Array of 768-dimensional float arrays
   */
  async generateBatchEmbeddings(texts: string[]): Promise<number[][]> {
    this.logger.log(`[embedding-batch] processing ${texts.length} chunks`);
    const embeddings: number[][] = [];

    for (let i = 0; i < texts.length; i++) {
      const vector = await this.generateEmbedding(texts[i]);
      embeddings.push(vector);
      if ((i + 1) % 50 === 0 || i === texts.length - 1) {
        this.logger.log(
          `[embedding-batch] progress: ${i + 1}/${texts.length} vectors generated`,
        );
      }
    }

    return embeddings;
  }
}
