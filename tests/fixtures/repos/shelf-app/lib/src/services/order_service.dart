import '../models/order.dart';
import 'store.dart';

/// Business rules for placing and finding orders.
class OrderService {
  OrderService(this._store);

  final Store _store;
  int _next = 1;

  int count() => _store.all().length;

  Order place(String customer, int cents) {
    final order = Order(id: 'o${_next++}', customer: customer, cents: cents);
    _store.save(order);
    return order;
  }

  Order? find(String id) {
    return _store.get(id);
  }
}
