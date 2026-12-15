#include "shop/order_repository.h"

namespace shop {

Order OrderRepository::save(Order order) {
    order.id = next_id_++;
    orders_[order.id] = order;
    return order;
}

std::optional<Order> OrderRepository::find(int id) const {
    auto it = orders_.find(id);
    if (it == orders_.end()) {
        return std::nullopt;
    }
    return it->second;
}

}  // namespace shop
