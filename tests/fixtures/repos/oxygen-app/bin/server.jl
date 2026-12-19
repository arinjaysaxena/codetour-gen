using Shop

if abspath(PROGRAM_FILE) == @__FILE__
    port = parse(Int, get(ENV, "PORT", "8080"))
    Shop.serve(port)
end
