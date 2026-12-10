class Order
  attr_reader :id, :customer_id, :items

  def initialize(id, customer_id, items)
    @id = id
    @customer_id = customer_id
    @items = items
  end

  def total_cents
    items.sum { |item| item.fetch(:price_cents) * item.fetch(:quantity) }
  end

  def to_h
    { id: id, customer_id: customer_id, total_cents: total_cents }
  end
end
