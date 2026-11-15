import { Injectable, Logger, OnModuleInit } from '@nestjs/common';
import { QdrantClient } from '@qdrant/js-client-rest';
import { DocumentChunk } from '../documents/chunking.service';

export interface QdrantPointPayload {
  chunkId: string;
  documentId: string;
  filename: string;
  text: string;
  chunkIndex: number;
  totalChunks: number;
  characterCount: number;
}

export interface SearchResult {
  chunkId: string;
  documentId: string;
  filename: string;
  text: string;
  chunkIndex: number;
  totalChunks: number;
  score: number;
}

@Injectable()
export class VectorStoreService implements OnModuleInit {
  private readonly logger = new Logger(VectorStoreService.name);
  private qdrantClient: QdrantClient;

  private readonly qdrantUrl =
    process.env.QDRANT_URL ?? 'http://qdrant:6333';
  private readonly collectionName =
    process.env.QDRANT_COLLECTION ?? 'legal_documents';
  private readonly vectorDimensions = 768; // nomic-embed-text outputs 768 dimensions

  onModuleInit() {
    this.logger.log(`Initializing Qdrant client at ${this.qdrantUrl}...`);
    this.qdrantClient = new QdrantClient({ url: this.qdrantUrl });
    this.ensureCollectionExists().catch((err) =>
      this.logger.error(`Error creating Qdrant collection ${this.collectionName}:`, err),
    );
  }

  /**
   * Ensures the legal_documents collection exists in Qdrant with 768 dimensions and Cosine distance.
   */
  async ensureCollectionExists(): Promise<void> {
    try {
      const collections = await this.qdrantClient.getCollections();
      const exists = collections.collections.some(
        (c) => c.name === this.collectionName,
      );

      if (!exists) {
        this.logger.log(
          `Collection "${this.collectionName}" not found. Creating with vectorSize=${this.vectorDimensions}, distance=Cosine...`,
        );
        await this.qdrantClient.createCollection(this.collectionName, {
          vectors: {
            size: this.vectorDimensions,
            distance: 'Cosine',
          },
        });
        this.logger.log(`Collection "${this.collectionName}" created successfully!`);
      } else {
        this.logger.log(`Collection "${this.collectionName}" already exists.`);
      }
    } catch (err) {
      this.logger.error(`Failed to reach Qdrant at ${this.qdrantUrl}:`, err);
    }
  }

  /**
   * Upsert chunks and their 768D vector embeddings into Qdrant.
   *
   * @param chunks Array of text chunks
   * @param embeddings Array of 768D number arrays
   */
  async upsertChunks(
    chunks: DocumentChunk[],
    embeddings: number[][],
  ): Promise<boolean> {
    if (chunks.length !== embeddings.length) {
      throw new Error(
        `Mismatch between chunk count (${chunks.length}) and embedding count (${embeddings.length}).`,
      );
    }

    this.logger.log(
      `[qdrant-upsert] preparing ${chunks.length} points for collection "${this.collectionName}"`,
    );

    const points = chunks.map((chunk, idx) => ({
      id: chunk.id, // UUID format
      vector: embeddings[idx], // 768 float numbers
      payload: {
        chunkId: chunk.id,
        documentId: chunk.documentId,
        filename: chunk.metadata.originalName,
        text: chunk.content,
        chunkIndex: chunk.chunkIndex,
        totalChunks: chunk.metadata.totalChunks,
        characterCount: chunk.characterCount,
      } as Record<string, unknown>,
    }));

    // Batch upsert in groups of 100 for network efficiency
    const batchSize = 100;
    for (let i = 0; i < points.length; i += batchSize) {
      const batch = points.slice(i, i + batchSize);
      await this.qdrantClient.upsert(this.collectionName, {
        wait: true,
        points: batch,
      });
      this.logger.log(
        `[qdrant-upsert] batch ${Math.floor(i / batchSize) + 1}/${Math.ceil(points.length / batchSize)} upserted (${batch.length} points)`,
      );
    }

    this.logger.log(
      `Successfully indexed ${chunks.length} chunks into Qdrant collection "${this.collectionName}"!`,
    );
    return true;
  }

  /**
   * Search for top-K most similar text chunks using a 768D query vector.
   *
   * @param queryVector 768D float array generated from user's search query
   * @param limit Top-K results to return (default 4)
   * @param documentId Optional document ID to filter search scope
   * @returns Array of SearchResult objects sorted by score descending
   */
  async searchSimilar(
    queryVector: number[],
    limit = 4,
    documentId?: string,
  ): Promise<SearchResult[]> {
    this.logger.log(
      `[qdrant-search] executing similarity search (limit: ${limit}${documentId ? `, docFilter: ${documentId}` : ''})...`,
    );

    const filter = documentId
      ? {
          must: [
            {
              key: 'documentId',
              match: {
                value: documentId,
              },
            },
          ],
        }
      : undefined;

    // Fetch a larger candidate pool to deduplicate identical chunks from previous re-uploads
    const points = await this.qdrantClient.search(this.collectionName, {
      vector: queryVector,
      limit: Math.max(limit * 3, 12),
      filter,
      with_payload: true,
    });

    const uniqueResults: SearchResult[] = [];
    const seenTexts = new Set<string>();

    for (const p of points) {
      const payload = (p.payload as Record<string, any>) ?? {};
      const rawText = (payload.text as string) || '';
      // Normalizing the first 80 characters of text to filter identical/duplicate excerpts
      const textKey = rawText.trim().slice(0, 80);
      if (seenTexts.has(textKey)) {
        continue;
      }
      seenTexts.add(textKey);

      uniqueResults.push({
        chunkId: (payload.chunkId as string) || String(p.id),
        documentId: (payload.documentId as string) || '',
        filename: (payload.filename as string) || '',
        text: rawText,
        chunkIndex: (payload.chunkIndex as number) ?? 0,
        totalChunks: (payload.totalChunks as number) ?? 0,
        score: p.score,
      });

      if (uniqueResults.length >= limit) {
        break;
      }
    }

    this.logger.log(
      `[qdrant-search] Qdrant matched ${points.length} points, deduplicated to ${uniqueResults.length} unique chunks`,
    );

    return uniqueResults;
  }

  /**
   * Get collection info / stats.
   */
  async getCollectionInfo() {
    try {
      const info = await this.qdrantClient.getCollection(this.collectionName);
      return {
        success: true,
        collection: this.collectionName,
        pointsCount: info.points_count ?? 0,
        status: info.status,
      };
    } catch (err: any) {
      return {
        success: false,
        error: err.message || 'Could not fetch collection info from Qdrant.',
      };
    }
  }

  /**
   * Delete all points belonging to a specific document ID.
   */
  async deleteDocumentPoints(documentId: string): Promise<boolean> {
    try {
      await this.qdrantClient.delete(this.collectionName, {
        filter: {
          must: [
            {
              key: 'documentId',
              match: {
                value: documentId,
              },
            },
          ],
        },
      });
      this.logger.log(`Deleted vectors for documentId="${documentId}" from Qdrant.`);
      return true;
    } catch (err) {
      this.logger.error(`Error deleting vectors for documentId="${documentId}":`, err);
      return false;
    }
  }
}
