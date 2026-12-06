import { Router } from 'express';
import { db } from '../db';
import { OrderService } from '../services/orderService';

const service = new OrderService(db);
export const ordersRouter = Router();

ordersRouter.post('/', (req, res) => {
  const order = service.place(String(req.body.customer), Number(req.body.quantity));
  res.status(201).json(order);
});

ordersRouter.get('/:id', (req, res) => {
  const order = service.find(Number(req.params.id));
  if (!order) return res.status(404).json({ error: 'not found' });
  return res.json(order);
});
