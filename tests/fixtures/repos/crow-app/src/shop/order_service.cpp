#include "shop/order_service.h"

#include <stdexcept>

namespace shop {

OrderService::OrderService(OrderRepository& repository) : repository_(repository) {}

Order OrderService::create(const std::string& customer, long cents) {
    validate(customer, cents);
    Order order;
    order.customer = customer;
    order.cents = cents;
    return repository_.save(order);
}

Order OrderService::get(int id) const {
    auto found = repository_.find(id);
    if (!found) {
        throw std::out_of_range("order not found");
    }
    return *found;
}

void OrderService::validate(const std::string& customer, long cents) const {
    if (customer.empty() || cents <= 0) {
        throw std::invalid_argument("invalid order");
    }
}

}  // namespace shop
