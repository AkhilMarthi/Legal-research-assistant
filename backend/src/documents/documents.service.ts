import { Injectable, Logger, NotFoundException } from '@nestjs/common';
import { randomUUID } from 'crypto';
import { extname } from 'path';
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
  ) {}

  /**
   * Register newly uploaded file & trigger background parsing.
   */
  create(file: any): DocumentMeta {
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

    // Fire-and-forget async parsing so upload HTTP response returns immediately!
    this.parseDocument(docId).catch((err) =>
      this.logger.error(`Error parsing document ${docId}:`, err),
    );

    return docMeta;
  }

  /**
   * Parse document text based on file extension / MIME type.
   */
  async parseDocument(id: string): Promise<DocumentMeta> {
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

      this.logger.log(
        `Successfully parsed document "${doc.originalName}" (${doc.characterCount} chars, ${doc.pageCount} pages)`,
      );
    } catch (err: any) {
      this.logger.error(`Parsing failed for document ${id}:`, err);
      doc.status = 'failed';
      doc.error = err.message || 'Parsing failed';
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

  updateStatus(id: string, status: DocumentStatus): DocumentMeta {
    const doc = this.findOne(id);
    doc.status = status;
    this.documents.set(id, doc);
    return doc;
  }

  remove(id: string): boolean {
    this.findOne(id);
    return this.documents.delete(id);
  }
}
