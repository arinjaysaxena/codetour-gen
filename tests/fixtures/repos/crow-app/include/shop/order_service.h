#pragma once

#include "shop/order.h"
#include "shop/order_repository.h"

namespace shop {

class OrderService {
public:
    explicit OrderService(OrderRepository& repository);

    Order create(const std::string& customer, long cents);
    Order get(int id) const;

private:
    void validate(const std::string& customer, long cents) const;

    OrderRepository& repository_;
};

}  // namespace shop
