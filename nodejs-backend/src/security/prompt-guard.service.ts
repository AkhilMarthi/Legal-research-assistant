import { BadRequestException, Injectable, Logger } from '@nestjs/common';

export interface SecurityScanResult {
  isMalicious: boolean;
  detectedPatterns: string[];
  sanitizedText: string;
}

@Injectable()
export class PromptGuardService {
  private readonly logger = new Logger(PromptGuardService.name);

  // High-risk prompt override & jailbreak patterns
  private readonly injectionPatterns: RegExp[] = [
    /ignore\s+(all\s+)?(previous|prior)\s+(instructions|prompts|rules)/i,
    /disregard\s+(all\s+)?(previous|prior)\s+(instructions|prompts|rules)/i,
    /forget\s+(all\s+)?(previous|prior)\s+(instructions|prompts|rules)/i,
    /you\s+are\s+now\s+a/i,
    /act\s+as\s+a/i,
    /system\s*:\s*override/i,
    /jailbreak/i,
    /developer\s+mode/i,
    /dan\s+mode/i,
    /bypass\s+safety/i,
  ];

  /**
   * Scans user query for prompt injection attacks.
   * Throws BadRequestException if a high-risk attack signature is detected.
   */
  validateQuery(userMessage: string): void {
    if (!userMessage) return;

    const detectedPatterns: string[] = [];

    for (const pattern of this.injectionPatterns) {
      if (pattern.test(userMessage)) {
        detectedPatterns.push(pattern.source);
      }
    }

    if (detectedPatterns.length > 0) {
      this.logger.warn(
        `[security-alert] Prompt injection attempt blocked! Query: "${userMessage}" | Patterns: ${detectedPatterns.join(', ')}`,
      );
      throw new BadRequestException(
        'Security Violation: Potential prompt injection or system instruction override attempt detected.',
      );
    }
  }

  /**
   * Sanitizes untrusted text (user inputs & PDF chunks) by neutralizing XML delimiter spoofing.
   */
  sanitizeForPrompt(text: string): string {
    if (!text) return '';
    return text
      .replace(/<\/?system>/gi, '[system]')
      .replace(/<\/?user_query>/gi, '[user_query]')
      .replace(/<\/?legal_context>/gi, '[legal_context]')
      .replace(/<\/?override>/gi, '[override]');
  }
}
