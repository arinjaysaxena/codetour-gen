module Store

using ..Models: Order

export OrderStore, insert!, find, count_orders

"""An in-memory order table."""
mutable struct OrderStore
    orders::Dict{Int,Order}
    next_id::Int
end

OrderStore() = OrderStore(Dict{Int,Order}(), 1)

"""Save a new order for `customer` and return it with its id."""
function insert!(store::OrderStore, customer::AbstractString, cents::Integer)
    order = Order(store.next_id, customer, cents)
    store.orders[order.id] = order
    store.next_id += 1
    return order
end

"""Look an order up by id, or return `nothing`."""
function find(store::OrderStore, id::Integer)
    return get(store.orders, id, nothing)
end

count_orders(store::OrderStore) = length(store.orders)

end # module
