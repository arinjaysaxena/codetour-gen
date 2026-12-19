module Util

export format_money

"""Format an amount in cents as dollars and cents, e.g. 1999 becomes 19.99 USD."""
function format_money(cents::Integer)
    dollars, rest = divrem(cents, 100)
    return string(dollars, ".", lpad(rest, 2, "0"), " USD")
end

end # module
