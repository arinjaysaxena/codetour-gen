import 'dart:convert';
import 'dart:io';

import '../models/order.dart';

/// A JSON file that holds every order.
class Store {
  Store._(this._file, this._orders);

  factory Store.open(String path) {
    final file = File(path);
    final orders = <String, Order>{};
    if (file.existsSync()) {
      final raw = jsonDecode(file.readAsStringSync()) as List<dynamic>;
      for (final item in raw) {
        final order = Order.fromJson(item as Map<String, dynamic>);
        orders[order.id] = order;
      }
    }
    return Store._(file, orders);
  }

  final File _file;
  final Map<String, Order> _orders;

  List<Order> all() => _orders.values.toList();

  Order? get(String id) => _orders[id];

  void save(Order order) {
    _orders[order.id] = order;
    _flush();
  }

  void _flush() {
    _file.writeAsStringSync(jsonEncode(all().map((o) => o.toJson()).toList()));
  }
}
