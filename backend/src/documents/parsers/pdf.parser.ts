import { Injectable, Logger } from '@nestjs/common';
import * as fs from 'fs/promises';

// eslint-disable-next-line @typescript-eslint/no-var-requires
const pdfParse = require('pdf-parse');

export interface ParsedDocumentResult {
  text: string;
  pageCount: number;
  info?: any;
}

@Injectable()
export class PdfParser {
  private readonly logger = new Logger(PdfParser.name);

  async parse(filePath: string): Promise<ParsedDocumentResult> {
    try {
      this.logger.log(`Parsing PDF document from path: ${filePath}`);
      const dataBuffer = await fs.readFile(filePath);

      // pdf-parse v1.1.1 exported main function signature
      const parsedData = await (pdfParse.default || pdfParse)(dataBuffer);

      this.logger.log(
        `Successfully parsed PDF (${parsedData.numpages} pages, ${parsedData.text.length} characters)`,
      );

      return {
        text: parsedData.text,
        pageCount: parsedData.numpages,
        info: parsedData.info,
      };
    } catch (error) {
      this.logger.error(`Failed to parse PDF file at ${filePath}:`, error);
      throw error;
    }
  }
}
