require_relative "../repositories/in_memory_order_repository"
require_relative "../models/order"

class OrderService
  def initialize(repository = Shop::InMemoryOrderRepository.new)
    @repository = repository
    @next_id = 1
  end

  def place_order(customer_id, items)
    order = Order.new(next_id, customer_id, items)
    @repository.save(order)
    order
  end

  def find_order(id)
    @repository.find(id)
  end

  private

  def next_id
    @next_id += 1
  end
end
