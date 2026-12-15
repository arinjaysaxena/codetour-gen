#include "routes.h"

#include <stdexcept>

static crow::json::wvalue to_json(const shop::Order& order) {
    crow::json::wvalue body;
    body["id"] = order.id;
    body["customer"] = order.customer;
    body["cents"] = order.cents;
    return body;
}

void register_routes(crow::SimpleApp& app, shop::OrderService& service) {
    CROW_ROUTE(app, "/orders").methods(crow::HTTPMethod::POST)([&service](const crow::request& req) {
        auto payload = crow::json::load(req.body);
        if (!payload) {
            return crow::response(400);
        }
        try {
            auto order = service.create(payload["customer"].s(), payload["cents"].i());
            return crow::response(201, to_json(order));
        } catch (const std::invalid_argument&) {
            return crow::response(422);
        }
    });

    CROW_ROUTE(app, "/orders/<int>")([&service](int id) {
        try {
            return crow::response(to_json(service.get(id)));
        } catch (const std::out_of_range&) {
            return crow::response(404);
        }
    });
}
