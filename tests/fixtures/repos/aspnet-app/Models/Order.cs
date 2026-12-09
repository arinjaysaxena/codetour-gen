namespace Shop.Models;

public record Order(long Id, string Customer, decimal Total);

public enum OrderStatus
{
    Open,
    Paid,
    Shipped,
}
