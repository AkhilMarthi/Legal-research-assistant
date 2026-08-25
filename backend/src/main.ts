import { NestFactory } from '@nestjs/core';
import { AppModule } from './app.module';
import { AllExceptionsFilter } from './common/filters/all-exceptions.filter';

async function bootstrap() {
  const app = await NestFactory.create(AppModule);

  // Phase 18: Enable Graceful Shutdown Hooks (handles SIGTERM / SIGINT)
  app.enableShutdownHooks();

  // Phase 18: Register Global Exception Filter with Correlation ID support
  app.useGlobalFilters(new AllExceptionsFilter());

  // Enable CORS so the React frontend (on port 5173) can call the backend.
  app.enableCors({
    origin: '*',
    methods: ['GET', 'POST', 'PUT', 'DELETE', 'PATCH'],
  });

  const port = process.env.PORT ?? 3000;
  await app.listen(port);
  console.log(`🚀 Production-Hardened Backend running on http://localhost:${port}`);
}
bootstrap();
