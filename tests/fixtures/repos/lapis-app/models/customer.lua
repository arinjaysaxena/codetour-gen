local Order = require("models.order")
local store = require("services.store")

local Customer = {}
Customer.__index = Customer

function Customer.new(id, name)
  return setmetatable({ id = id, name = name }, Customer)
end

function Customer.find(id)
  return store.get("customers", id)
end

function Customer:orders()
  local result = {}
  for _, order in ipairs(store.all("orders")) do
    if order.customer_id == self.id then
      result[#result + 1] = Order.new(order.id, order.customer_id, order.lines)
    end
  end
  return result
end

function Customer:to_table()
  return { id = self.id, name = self.name }
end

return Customer
