namespace Shop

/// Where an order is in its life.
type Status =
    | Pending
    | Paid of reference: string
    | Shipped

/// One line of an order.
type Line = { Sku: string; Quantity: int; UnitPrice: decimal }

/// An order as the shop stores it.
type Order =
    { Id: int
      Customer: string
      Lines: Line list
      Status: Status }
