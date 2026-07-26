import { Injectable, Logger } from '@nestjs/common';
import * as fs from 'fs/promises';
import { ParsedDocumentResult } from './pdf.parser';

@Injectable()
export class TxtParser {
  private readonly logger = new Logger(TxtParser.name);

  async parse(filePath: string): Promise<ParsedDocumentResult> {
    this.logger.log(`Parsing TXT document from path: ${filePath}`);
    const text = await fs.readFile(filePath, 'utf-8');

    return {
      text: text.trim(),
      pageCount: 1,
    };
  }
}
