local Order = require("models.order")
local Customer = require("models.customer")
local store = require("services.store")

local OrderService = {}

local function check_customer(customer_id)
  if not Customer.find(customer_id) then
    return nil, "unknown customer"
  end
  return true
end

function OrderService.place(customer_id, lines)
  local ok, err = check_customer(customer_id)
  if not ok then
    return nil, err
  end
  local order = Order.new(store.next_id(), customer_id, lines)
  local valid, reason = order:validate()
  if not valid then
    return nil, reason
  end
  return store.put("orders", order.id, order)
end

function OrderService.find(id)
  return store.get("orders", id)
end

return OrderService
