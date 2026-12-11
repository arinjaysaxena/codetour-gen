import Foundation

public protocol OrderRepository: Sendable {
    func save(_ order: Order) throws
    func find(id: Int) -> Order?
}

public final class InMemoryOrderRepository: OrderRepository, @unchecked Sendable {
    private var orders: [Int: Order] = [:]
    private let lock = NSLock()

    public init() {}

    public func save(_ order: Order) throws {
        lock.lock()
        defer { lock.unlock() }
        orders[order.id] = order
    }

    public func find(id: Int) -> Order? {
        lock.lock()
        defer { lock.unlock() }
        return orders[id]
    }
}
