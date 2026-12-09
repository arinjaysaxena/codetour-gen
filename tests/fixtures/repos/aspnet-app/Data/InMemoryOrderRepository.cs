using System.Collections.Generic;
using Shop.Models;

namespace Shop.Data;

public class InMemoryOrderRepository : IOrderRepository
{
    private readonly Dictionary<long, Order> _orders = new();

    public Order Save(Order order)
    {
        _orders[order.Id] = order;
        return order;
    }

    public Order? Find(long id)
    {
        return _orders.TryGetValue(id, out var order) ? order : null;
    }
}
