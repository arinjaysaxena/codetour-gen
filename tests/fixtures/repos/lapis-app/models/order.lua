local money = require("util.money")

local Order = {}
Order.__index = Order

function Order.new(id, customer_id, lines)
  local self = setmetatable({}, Order)
  self.id = id
  self.customer_id = customer_id
  self.lines = lines or {}
  return self
end

function Order:total()
  local sum = 0
  for _, line in ipairs(self.lines) do
    sum = sum + line.price * line.quantity
  end
  return money.round(sum)
end

function Order:validate()
  if #self.lines == 0 then
    return false, "an order needs at least one line"
  end
  return true
end

function Order:to_table()
  return {
    id = self.id,
    customer_id = self.customer_id,
    total = self:total(),
  }
end

return Order
