import Shop
import Vapor

func routes(_ app: Application) throws {
    let service = OrderService(repository: InMemoryOrderRepository())
    let orders = OrderController(service: service)

    app.post("orders", use: orders.create)
    app.get("orders", ":id", use: orders.show)
}
