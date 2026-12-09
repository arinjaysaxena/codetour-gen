using System;
using Shop.Data;
using Shop.Models;

namespace Shop.Services;

public class OrderService
{
    private readonly IOrderRepository _repository;

    public OrderService(IOrderRepository repository)
    {
        _repository = repository;
    }

    public Order Place(string customer, decimal total)
    {
        if (total <= 0)
        {
            throw new ArgumentException("total must be positive");
        }
        var order = new Order(DateTime.UtcNow.Ticks, customer, total);
        return _repository.Save(order);
    }

    public Order? Lookup(long id)
    {
        return _repository.Find(id);
    }
}
