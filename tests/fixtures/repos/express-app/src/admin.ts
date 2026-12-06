import { OrderService } from './services/orderService';
import { db } from './db';

const service = new OrderService(db);
console.log(`orders: ${service.count()}`);
