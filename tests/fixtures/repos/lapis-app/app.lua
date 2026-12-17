local lapis = require("lapis")
local json_params = require("lapis.application").json_params
local OrderService = require("services.order_service")
local Customers = require("models.customer")
local config = require("config")

local app = lapis.Application()

app:get("/", function(self)
  return { json = { name = config.name, status = "ok" } }
end)

app:post("/orders", json_params(function(self)
  local order, err = OrderService.place(self.params.customer_id, self.params.lines)
  if not order then
    return { status = 422, json = { error = err } }
  end
  return { status = 201, json = order:to_table() }
end))

app:get("/orders/:id", function(self)
  local order = OrderService.find(tonumber(self.params.id))
  if not order then
    return { status = 404, json = { error = "order not found" } }
  end
  return { json = order:to_table() }
end)

app:match("customers", "/customers/:id", function(self)
  local customer = Customers.find(tonumber(self.params.id))
  if not customer then
    return { status = 404, json = { error = "customer not found" } }
  end
  return { json = customer:to_table() }
end)

return app
