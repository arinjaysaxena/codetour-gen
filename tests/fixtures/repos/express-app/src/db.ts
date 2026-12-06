export interface OrderRecord {
  id: number;
  customer: string;
  quantity: number;
}

export class Database {
  private rows = new Map<number, OrderRecord>();

  insert(row: OrderRecord): OrderRecord {
    this.rows.set(row.id, row);
    return row;
  }

  find(id: number): OrderRecord | undefined {
    return this.rows.get(id);
  }

  size(): number {
    return this.rows.size;
  }
}

export const db = new Database();
