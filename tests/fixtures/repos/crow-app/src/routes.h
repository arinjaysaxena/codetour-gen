#pragma once

#include "crow.h"
#include "shop/order_service.h"

void register_routes(crow::SimpleApp& app, shop::OrderService& service);
