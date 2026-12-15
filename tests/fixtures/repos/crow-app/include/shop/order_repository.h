#pragma once

#include <map>
#include <optional>

#include "shop/order.h"

namespace shop {

class OrderRepository {
public:
    Order save(Order order);
    std::optional<Order> find(int id) const;

private:
    std::map<int, Order> orders_;
    int next_id_ = 1;
};

}  // namespace shop
