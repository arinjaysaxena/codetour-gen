import Foundation

public enum OrderError: Error {
    case invalidTotal
}

public final class OrderService: Sendable {
    private let repository: OrderRepository

    public init(repository: OrderRepository) {
        self.repository = repository
    }

    public func create(customerId: Int, total: Decimal) throws -> Order {
        let order = Order(id: nextId(), customerId: customerId, total: total)
        try validate(order)
        try repository.save(order)
        return order
    }

    public func find(id: Int) -> Order? {
        repository.find(id: id)
    }

    private func validate(_ order: Order) throws {
        if order.total <= 0 {
            throw OrderError.invalidTotal
        }
    }

    private func nextId() -> Int {
        Int(Date().timeIntervalSince1970)
    }
}

extension OrderService {
    public func total(for customerId: Int) -> Decimal {
        find(id: customerId)?.total ?? 0
    }
}
