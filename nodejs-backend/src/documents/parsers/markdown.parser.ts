import { Injectable, Logger } from '@nestjs/common';
import * as fs from 'fs/promises';
import { ParsedDocumentResult } from './pdf.parser';

@Injectable()
export class MarkdownParser {
  private readonly logger = new Logger(MarkdownParser.name);

  async parse(filePath: string): Promise<ParsedDocumentResult> {
    this.logger.log(`Parsing Markdown document from path: ${filePath}`);
    const rawContent = await fs.readFile(filePath, 'utf-8');

    // Strip basic Markdown headers/syntax for clean plain text processing
    const cleanText = rawContent
      .replace(/^#+\s+/gm, '') // Remove heading hashes #
      .replace(/\*\*(.*?)\*\*/g, '$1') // Remove bold **
      .replace(/\*(.*?)\*/g, '$1') // Remove italic *
      .replace(/\[(.*?)\]\((.*?)\)/g, '$1') // Remove links [text](url)
      .trim();

    return {
      text: cleanText,
      pageCount: 1,
    };
  }
}
