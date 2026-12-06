import type { Database, OrderRecord } from '../db';

export class OrderService {
  private nextId = 1;

  constructor(private readonly db: Database) {}

  place(customer: string, quantity: number): OrderRecord {
    if (quantity < 1) throw new Error('quantity must be positive');
    return this.db.insert({ id: this.nextId++, customer, quantity });
  }

  find(id: number): OrderRecord | undefined {
    return this.db.find(id);
  }

  count(): number {
    return this.db.size();
  }
}
