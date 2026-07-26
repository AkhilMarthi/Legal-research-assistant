import { Module } from '@nestjs/common';
import { DocumentsController } from './documents.controller';
import { DocumentsService } from './documents.service';
import { MarkdownParser } from './parsers/markdown.parser';
import { PdfParser } from './parsers/pdf.parser';
import { TxtParser } from './parsers/txt.parser';

@Module({
  controllers: [DocumentsController],
  providers: [DocumentsService, PdfParser, MarkdownParser, TxtParser],
  exports: [DocumentsService],
})
export class DocumentsModule {}
