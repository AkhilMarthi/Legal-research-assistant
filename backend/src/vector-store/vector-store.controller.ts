import { Controller, Get } from '@nestjs/common';
import { VectorStoreService } from './vector-store.service';

@Controller('vector-store')
export class VectorStoreController {
  constructor(private readonly vectorStoreService: VectorStoreService) {}

  @Get('info')
  async getInfo() {
    return this.vectorStoreService.getCollectionInfo();
  }
}
