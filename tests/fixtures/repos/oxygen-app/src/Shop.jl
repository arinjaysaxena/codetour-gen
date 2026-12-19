"""Shop: a small order service built on Oxygen."""
module Shop

include("Util.jl")
include("Models.jl")
include("Store.jl")
include("Orders.jl")
include("Routes.jl")

using .Routes: mount

export serve

"""Start the HTTP server on `port`."""
function serve(port::Integer = 8080)
    mount()
    Routes.start(port)
end

end # module
