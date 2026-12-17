import 'dart:convert';

import 'package:shelf/shelf.dart';
import 'package:shelf_router/shelf_router.dart';

import 'models/order.dart';
import 'services/order_service.dart';
import 'services/store.dart';

/// HTTP surface of the shop.
class OrderApi {
  OrderApi(Store store) : _service = OrderService(store);

  final OrderService _service;

  Handler get handler {
    final router = Router();
    router.get('/', _index);
    router.post('/orders', _create);
    router.get('/orders/<id>', _show);
    return router.call;
  }

  Response _index(Request request) {
    return Response.ok(jsonEncode({'orders': _service.count()}));
  }

  Future<Response> _create(Request request) async {
    final body = jsonDecode(await request.readAsString()) as Map<String, dynamic>;
    try {
      final order = _service.place(body['customer'] as String, body['cents'] as int);
      return Response(201, body: jsonEncode(order.toJson()));
    } on InvalidOrder catch (e) {
      return Response(422, body: e.message);
    }
  }

  Response _show(Request request, String id) {
    final order = _service.find(id);
    if (order == null) {
      return Response.notFound('no such order');
    }
    return Response.ok(jsonEncode(order.toJson()));
  }
}
