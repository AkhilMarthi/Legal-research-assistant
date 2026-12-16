import { Module } from '@nestjs/common';
import { APP_INTERCEPTOR } from '@nestjs/core';
import { AppController } from './app.controller';
import { AppService } from './app.service';
import { ChatModule } from './chat/chat.module';
import { LoggingInterceptor } from './common/interceptors/logging.interceptor';
import { DocumentsModule } from './documents/documents.module';
import { EmbeddingsModule } from './embeddings/embeddings.module';
import { MemoryModule } from './memory/memory.module';
import { SecurityModule } from './security/security.module';
import { VectorStoreModule } from './vector-store/vector-store.module';

@Module({
  imports: [ChatModule, DocumentsModule, EmbeddingsModule, VectorStoreModule, MemoryModule, SecurityModule],
  controllers: [AppController],
  providers: [
    AppService,
    {
      provide: APP_INTERCEPTOR,
      useClass: LoggingInterceptor,
    },
  ],
})
export class AppModule {}


