import {
  CallHandler,
  ExecutionContext,
  Injectable,
  Logger,
  NestInterceptor,
} from '@nestjs/common';
import { randomUUID } from 'crypto';
import { Observable } from 'rxjs';
import { tap } from 'rxjs/operators';

@Injectable()
export class LoggingInterceptor implements NestInterceptor {
  private readonly logger = new Logger('HTTP');

  intercept(context: ExecutionContext, next: CallHandler): Observable<any> {
    const request = context.switchToHttp().getRequest();
    const response = context.switchToHttp().getResponse();

    if (!request || !response || typeof request.header !== 'function') {
      return next.handle();
    }

    // Extract existing Correlation ID or generate a new UUID
    const correlationId =
      request.header('x-correlation-id') ||
      request.header('x-request-id') ||
      `req_${randomUUID().substring(0, 8)}`;

    // Attach correlationId to request object and response headers
    request.correlationId = correlationId;
    if (typeof response.setHeader === 'function') {
      response.setHeader('X-Correlation-ID', correlationId);
    }

    const { method, url, ip } = request;
    const userAgent = request.header('user-agent') || 'unknown';
    const startTime = Date.now();

    return next.handle().pipe(
      tap({
        next: () => {
          const durationMs = Date.now() - startTime;
          const statusCode = response.statusCode || 200;

          // Structured JSON log format
          const logPayload = {
            timestamp: new Date().toISOString(),
            level: 'INFO',
            correlationId,
            method,
            url,
            statusCode,
            durationMs,
            ip,
            userAgent,
          };

          this.logger.log(
            `[${correlationId}] ${method} ${url} ${statusCode} - ${durationMs}ms`,
            JSON.stringify(logPayload),
          );
        },
        error: (err) => {
          const durationMs = Date.now() - startTime;
          const statusCode = err.status || err.statusCode || 500;

          const errorPayload = {
            timestamp: new Date().toISOString(),
            level: 'ERROR',
            correlationId,
            method,
            url,
            statusCode,
            durationMs,
            errorName: err.name,
            errorMessage: err.message,
          };

          this.logger.error(
            `[${correlationId}] ${method} ${url} ${statusCode} - ${durationMs}ms - Error: ${err.message}`,
            JSON.stringify(errorPayload),
          );
        },
      }),
    );
  }
}
