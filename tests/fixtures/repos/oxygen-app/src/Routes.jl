module Routes

using Oxygen
using HTTP
using ..Orders: OrderService, place, lookup, tally
using ..Util: format_money

export mount, start

const SERVICE = Ref(OrderService())

"""HTTP surface of the shop."""
function mount()
    @get "/" function index(req::HTTP.Request)
        return Dict("orders" => tally(SERVICE[]))
    end

    @post "/orders" function create(req::HTTP.Request)
        body = json(req)
        order = place(SERVICE[], body["customer"], body["cents"])
        return Dict("id" => order.id, "total" => format_money(order.total_cents))
    end

    @get "/orders/{id}" function show(req::HTTP.Request, id::String)
        order = lookup(SERVICE[], id)
        order === nothing && return HTTP.Response(404)
        return Dict("id" => order.id, "customer" => order.customer)
    end
end

start(port::Integer) = serve(port = port)

end # module
