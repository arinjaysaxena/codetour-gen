import 'dart:io';

import 'package:shelf/shelf_io.dart' as io;
import 'package:shop/src/routes.dart';
import 'package:shop/src/services/store.dart';

Future<void> main(List<String> args) async {
  final port = int.parse(Platform.environment['PORT'] ?? '8080');
  final store = Store.open(Platform.environment['SHOP_DB'] ?? 'shop.json');
  final api = OrderApi(store);
  final server = await io.serve(api.handler, InternetAddress.anyIPv4, port);
  stdout.writeln('listening on ${server.port}');
}
