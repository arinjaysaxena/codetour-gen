module Models

export Item, Order, validate, total

"""Anything that can be bought and has a price in cents."""
abstract type Item end

"""A customer's order."""
struct Order <: Item
    id::Int
    customer::String
    total_cents::Int
end

"""Reject orders that cannot be placed."""
function validate(order::Order)
    isempty(order.customer) && throw(ArgumentError("customer is required"))
    order.total_cents > 0 || throw(ArgumentError("total must be positive"))
    return order
end

total(order::Order) = order.total_cents

end # module
