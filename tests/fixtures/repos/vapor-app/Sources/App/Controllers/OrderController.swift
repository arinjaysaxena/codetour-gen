import Shop
import Vapor

struct CreateOrder: Content {
    let customerId: Int
    let total: Decimal
}

struct OrderController {
    let service: OrderService

    func create(req: Request) throws -> Order {
        let body = try req.content.decode(CreateOrder.self)
        return try service.create(customerId: body.customerId, total: body.total)
    }

    func show(req: Request) throws -> Order {
        guard let id = req.parameters.get("id", as: Int.self),
              let order = service.find(id: id) else {
            throw Abort(.notFound)
        }
        return order
    }
}

extension Order: Content {}
