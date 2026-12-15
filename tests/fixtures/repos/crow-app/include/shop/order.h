#pragma once

#include <string>

namespace shop {

struct Order {
    int id = 0;
    std::string customer;
    long cents = 0;
};

}  // namespace shop
