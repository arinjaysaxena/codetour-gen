#include "crow.h"
#include "routes.h"
#include "shop/order_repository.h"
#include "shop/order_service.h"

int main() {
    crow::SimpleApp app;
    shop::OrderRepository repository;
    shop::OrderService service(repository);
    register_routes(app, service);
    app.port(8080).run();
    return 0;
}
