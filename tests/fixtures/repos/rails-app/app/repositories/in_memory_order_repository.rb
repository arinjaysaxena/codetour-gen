require_relative "order_repository"

module Shop
  class InMemoryOrderRepository
    include OrderRepository

    def initialize
      @orders = {}
    end

    def save(order)
      @orders[order.id] = order
    end

    def find(id)
      @orders[id.to_i]
    end

    private

    def reset!
      @orders.clear
    end
  end
end
