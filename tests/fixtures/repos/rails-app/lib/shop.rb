require "json"
require_relative "../app/services/order_service"

module Shop
  VERSION = "1.0.0"
end

if __FILE__ == $PROGRAM_NAME
  service = OrderService.new
  order = service.place_order(1, [{ price_cents: 250, quantity: 2 }])
  puts JSON.generate(order.to_h)
end
