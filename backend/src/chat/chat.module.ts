import { Module } from '@nestjs/common';
import { EmbeddingsModule } from '../embeddings/embeddings.module';
import { MemoryModule } from '../memory/memory.module';
import { SecurityModule } from '../security/security.module';
import { VectorStoreModule } from '../vector-store/vector-store.module';
import { ChatController } from './chat.controller';
import { ChatService } from './chat.service';

@Module({
  imports: [EmbeddingsModule, VectorStoreModule, MemoryModule, SecurityModule],
  controllers: [ChatController],
  providers: [ChatService],
})
export class ChatModule {}
