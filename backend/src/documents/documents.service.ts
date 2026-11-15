import { Injectable, Logger, NotFoundException } from '@nestjs/common';
import { randomUUID } from 'crypto';
import { existsSync, unlinkSync } from 'fs';
import { extname } from 'path';
import { EmbeddingsService } from '../embeddings/embeddings.service';
import { VectorStoreService } from '../vector-store/vector-store.service';
import { ChunkingService, DocumentChunk } from './chunking.service';
import { MarkdownParser } from './parsers/markdown.parser';
import { PdfParser } from './parsers/pdf.parser';
import { TxtParser } from './parsers/txt.parser';

export type DocumentStatus =
  | 'uploaded'
  | 'parsing'
  | 'parsed'
  | 'chunked'
  | 'embedding'
  | 'indexed'
  | 'failed';

export interface DocumentMeta {
  id: string;
  filename: string;
  originalName: string;
  mimetype: string;
  size: number;
  path: string;
  status: DocumentStatus;
  uploadedAt: string;
  extractedText?: string;
  previewText?: string;
  pageCount?: number;
  characterCount?: number;
  chunkCount?: number;
  error?: string;
}

@Injectable()
export class DocumentsService {
  private readonly logger = new Logger(DocumentsService.name);
  private readonly documents = new Map<string, DocumentMeta>();

  constructor(
    private readonly pdfParser: PdfParser,
    private readonly markdownParser: MarkdownParser,
    private readonly txtParser: TxtParser,
    private readonly chunkingService: ChunkingService,
    private readonly embeddingsService: EmbeddingsService,
    private readonly vectorStoreService: VectorStoreService,
  ) {}

  /**
   * Register newly uploaded file & trigger background parsing, chunking, embedding, and indexing.
   */
  create(file: any): DocumentMeta {
    // Check if a document with the exact same originalName was already uploaded
    const existing = Array.from(this.documents.values()).find(
      (d) => d.originalName === file.originalname,
    );

    if (existing) {
      this.logger.log(
        `[document-upload] Duplicate file "${file.originalname}" detected (status: "${existing.status}"). Skipping further processing.`,
      );
      // Clean up the temporary uploaded duplicate file from disk
      try {
        if (file.path && existsSync(file.path)) {
          unlinkSync(file.path);
        }
      } catch (err) {
        this.logger.warn(`Could not clean up duplicate temp file ${file.path}: ${err}`);
      }
      return existing;
    }

    const docId = randomUUID();
    const docMeta: DocumentMeta = {
      id: docId,
      filename: file.filename,
      originalName: file.originalname,
      mimetype: file.mimetype,
      size: file.size,
      path: file.path,
      status: 'uploaded',
      uploadedAt: new Date().toISOString(),
    };

    this.documents.set(docId, docMeta);

    // Fire-and-forget async processing pipeline
    this.parseAndChunkDocument(docId).catch((err) =>
      this.logger.error(`Error processing document ${docId}:`, err),
    );

    return docMeta;
  }

  /**
   * Parse document text, split into legal chunks, generate embeddings, and index into Qdrant.
   */
  async parseAndChunkDocument(id: string): Promise<DocumentMeta> {
    const doc = this.findOne(id);
    doc.status = 'parsing';
    this.documents.set(id, doc);

    try {
      const ext = extname(doc.originalName).toLowerCase();
      let result: { text: string; pageCount: number };

      if (ext === '.pdf' || doc.mimetype === 'application/pdf') {
        result = await this.pdfParser.parse(doc.path);
      } else if (['.md', '.markdown'].includes(ext)) {
        result = await this.markdownParser.parse(doc.path);
      } else {
        result = await this.txtParser.parse(doc.path);
      }

      doc.extractedText = result.text;
      doc.previewText = result.text.slice(0, 300) + (result.text.length > 300 ? '...' : '');
      doc.pageCount = result.pageCount;
      doc.characterCount = result.text.length;
      doc.status = 'parsed';

      // 1. Automatically run Chunking Strategy (Phase 6)
      const chunks = await this.chunkingService.chunkText(
        doc.id,
        doc.originalName,
        result.text,
      );

      doc.chunkCount = chunks.length;
      doc.status = 'chunked';
      this.documents.set(id, doc);

      // 2. Automatically generate 768D Vector Embeddings via Ollama (Phase 7)
      doc.status = 'embedding';
      this.documents.set(id, doc);

      const chunkTexts = chunks.map((c) => c.content);
      const embeddings = await this.embeddingsService.generateBatchEmbeddings(chunkTexts);


      // 3. Automatically Index vectors + metadata payload into Qdrant Vector DB (Phase 8)
      await this.vectorStoreService.upsertChunks(chunks, embeddings);
      doc.status = 'indexed';

      this.logger.log(
        `Successfully indexed document "${doc.originalName}": ${doc.characterCount} chars, ${doc.pageCount} pages, ${doc.chunkCount} chunks into Qdrant!`,
      );
    } catch (err: any) {
      this.logger.error(`Processing failed for document ${id}:`, err);
      doc.status = 'failed';
      doc.error = err.message || 'Processing failed';
    }

    this.documents.set(id, doc);
    return doc;
  }

  findAll(): DocumentMeta[] {
    return Array.from(this.documents.values()).sort(
      (a, b) => new Date(b.uploadedAt).getTime() - new Date(a.uploadedAt).getTime(),
    );
  }

  findOne(id: string): DocumentMeta {
    const doc = this.documents.get(id);
    if (!doc) {
      throw new NotFoundException(`Document with ID "${id}" not found.`);
    }
    return doc;
  }

  getExtractedText(id: string): { text: string; pageCount: number; originalName: string } {
    const doc = this.findOne(id);
    if (!doc.extractedText) {
      throw new NotFoundException(`Document "${id}" has not been parsed yet.`);
    }
    return {
      text: doc.extractedText,
      pageCount: doc.pageCount ?? 1,
      originalName: doc.originalName,
    };
  }

  getChunks(id: string): DocumentChunk[] {
    this.findOne(id);
    return this.chunkingService.getChunks(id);
  }

  updateStatus(id: string, status: DocumentStatus): DocumentMeta {
    const doc = this.findOne(id);
    doc.status = status;
    this.documents.set(id, doc);
    return doc;
  }

  remove(id: string): boolean {
    this.findOne(id);
    this.chunkingService.removeChunks(id);
    this.vectorStoreService.deleteDocumentPoints(id).catch((err) =>
      this.logger.error(`Failed to delete Qdrant vectors for doc ${id}:`, err),
    );
    return this.documents.delete(id);
  }
}

