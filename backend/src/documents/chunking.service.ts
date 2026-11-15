import { RecursiveCharacterTextSplitter } from '@langchain/textsplitters';
import { Injectable, Logger } from '@nestjs/common';
import { createHash, randomUUID } from 'crypto';

export interface DocumentChunk {
  id: string;
  documentId: string;
  chunkIndex: number;
  content: string;
  characterCount: number;
  metadata: {
    documentId: string;
    originalName: string;
    chunkIndex: number;
    totalChunks: number;
  };
}

/**
 * Deterministically derives an RFC 4122 compliant UUID from filename + chunkIndex.
 * Ensures re-uploading the same file updates/overwrites existing Qdrant points
 * rather than creating duplicate vector points.
 */
function generateDeterministicChunkId(originalName: string, chunkIndex: number): string {
  const hash = createHash('md5')
    .update(`${originalName}::chunk_${chunkIndex}`)
    .digest('hex');
  return `${hash.slice(0, 8)}-${hash.slice(8, 12)}-${hash.slice(12, 16)}-${hash.slice(16, 20)}-${hash.slice(20, 32)}`;
}

@Injectable()
export class ChunkingService {
  private readonly logger = new Logger(ChunkingService.name);

  // Store document chunks in memory (keyed by documentId)
  private readonly documentChunksMap = new Map<string, DocumentChunk[]>();

  /**
   * Configured Recursive Splitter for Legal Text:
   *  - chunkSize: 800 chars (~150-200 words, ideal size for vector embedding)
   *  - chunkOverlap: 150 chars (preserves context between chunk boundaries)
   *
   * Separator Priority Order:
   *  1. '\n\n' -> Paragraph & Section breaks (Keep whole legal clauses together)
   *  2. '\n'   -> Line breaks & Sub-sections
   *  3. '. '   -> Sentence boundaries (Never cut a sentence in half)
   *  4. ' '    -> Word boundaries (Never cut a word in half)
   *  5. ''     -> Character boundary (Last resort fallback)
   */
  private readonly textSplitter = new RecursiveCharacterTextSplitter({
    chunkSize: 800,
    chunkOverlap: 150,
    separators: ['\n\n', '\n', '. ', ' ', ''],
  });

  /**
   * Split document extracted text into overlapping chunks with metadata.
   */
  async chunkText(
    documentId: string,
    originalName: string,
    text: string,
  ): Promise<DocumentChunk[]> {
    this.logger.log(
      `Chunking text for document "${originalName}" (${text.length} characters)...`,
    );

    // Split text into raw string chunks
    const rawChunks = await this.textSplitter.splitText(text);
    const totalChunks = rawChunks.length;

    const chunks: DocumentChunk[] = rawChunks.map((content, index) => ({
      id: generateDeterministicChunkId(originalName, index),
      documentId,
      chunkIndex: index,
      content: content.trim(),
      characterCount: content.length,
      metadata: {
        documentId,
        originalName,
        chunkIndex: index,
        totalChunks,
      },
    }));

    this.documentChunksMap.set(documentId, chunks);

    this.logger.log(
      `Successfully generated ${totalChunks} chunks for document "${originalName}"`,
    );

    return chunks;
  }

  /**
   * Retrieve all generated chunks for a document.
   */
  getChunks(documentId: string): DocumentChunk[] {
    return this.documentChunksMap.get(documentId) ?? [];
  }

  /**
   * Delete chunks for a document.
   */
  removeChunks(documentId: string): boolean {
    return this.documentChunksMap.delete(documentId);
  }
}
