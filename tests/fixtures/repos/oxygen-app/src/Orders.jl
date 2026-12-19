module Orders

using ..Models
using ..Store: OrderStore, insert!, find, count_orders

export OrderService, place, lookup, tally

"""Business rules for orders, on top of a store."""
struct OrderService
    store::OrderStore
end

OrderService() = OrderService(OrderStore())

"""Validate and save a new order."""
function place(service::OrderService, customer::AbstractString, cents::Integer)
    draft = Models.Order(0, customer, cents)
    Models.validate(draft)
    return insert!(service.store, customer, Models.total(draft))
end

"""Find an order by its textual id."""
function lookup(service::OrderService, raw_id::AbstractString)
    id = tryparse(Int, raw_id)
    id === nothing && return nothing
    return find(service.store, id)
end

tally(service::OrderService) = count_orders(service.store)

end # module
