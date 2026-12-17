import '../util/money.dart';

class InvalidOrder implements Exception {
  InvalidOrder(this.message);

  final String message;
}

/// An order placed by a customer.
class Order {
  Order({required this.id, required this.customer, required this.cents}) {
    if (cents <= 0) {
      throw InvalidOrder('an order must cost something');
    }
  }

  factory Order.fromJson(Map<String, dynamic> json) {
    return Order(
      id: json['id'] as String,
      customer: json['customer'] as String,
      cents: json['cents'] as int,
    );
  }

  final String id;
  final String customer;
  final int cents;

  String get total => formatMoney(cents);

  Map<String, dynamic> toJson() {
    return {'id': id, 'customer': customer, 'cents': cents, 'total': total};
  }
}
