import {
  ArgumentsHost,
  Catch,
  ExceptionFilter,
  HttpException,
  HttpStatus,
  Logger,
} from '@nestjs/common';

@Catch()
export class AllExceptionsFilter implements ExceptionFilter {
  private readonly logger = new Logger(AllExceptionsFilter.name);

  catch(exception: unknown, host: ArgumentsHost) {
    const ctx = host.switchToHttp();
    const response = ctx.getResponse();
    const request = ctx.getRequest();

    // If HTTP headers have already been sent (e.g. SSE streaming in progress), do not attempt to write JSON headers
    if (response.headersSent) {
      return;
    }

    const correlationId = request?.correlationId || 'unknown_req';

    const status =
      exception instanceof HttpException
        ? exception.getStatus()
        : HttpStatus.INTERNAL_SERVER_ERROR;

    const message =
      exception instanceof HttpException
        ? exception.getResponse()
        : exception instanceof Error
        ? exception.message
        : 'Internal Server Error';

    const formattedMessage =
      typeof message === 'object' && message !== null && 'message' in message
        ? (message as any).message
        : message;

    const errorResponse = {
      statusCode: status,
      timestamp: new Date().toISOString(),
      path: request.url,
      correlationId,
      error: formattedMessage,
    };

    this.logger.error(
      `[${correlationId}] ${request.method} ${request.url} failed (${status}): ${JSON.stringify(formattedMessage)}`,
      exception instanceof Error ? exception.stack : undefined,
    );

    response.status(status).json(errorResponse);
  }
}
