import Foundation

public struct Order: Codable, Sendable {
    public let id: Int
    public let customerId: Int
    public var total: Decimal

    public init(id: Int, customerId: Int, total: Decimal) {
        self.id = id
        self.customerId = customerId
        self.total = total
    }
}
