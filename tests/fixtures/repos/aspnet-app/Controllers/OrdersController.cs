using Microsoft.AspNetCore.Mvc;
using Shop.Models;
using Shop.Services;

namespace Shop.Controllers;

[ApiController]
[Route("orders")]
public class OrdersController : ControllerBase
{
    private readonly OrderService _service;

    public OrdersController(OrderService service)
    {
        _service = service;
    }

    [HttpPost]
    public Order Create(string customer, decimal total)
    {
        return _service.Place(customer, total);
    }

    [HttpGet("{id}")]
    public Order? Get(long id)
    {
        return _service.Lookup(id);
    }
}
