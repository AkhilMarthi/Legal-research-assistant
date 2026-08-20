import { Module } from '@nestjs/common';
import { EmbeddingsModule } from '../embeddings/embeddings.module';
import { VectorStoreModule } from '../vector-store/vector-store.module';
import { ChunkingService } from './chunking.service';
import { DocumentsController } from './documents.controller';
import { DocumentsService } from './documents.service';
import { MarkdownParser } from './parsers/markdown.parser';
import { PdfParser } from './parsers/pdf.parser';
import { TxtParser } from './parsers/txt.parser';

@Module({
  imports: [EmbeddingsModule, VectorStoreModule],
  controllers: [DocumentsController],
  providers: [
    DocumentsService,
    ChunkingService,
    PdfParser,
    MarkdownParser,
    TxtParser,
  ],
  exports: [DocumentsService, ChunkingService],
})
export class DocumentsModule {}


