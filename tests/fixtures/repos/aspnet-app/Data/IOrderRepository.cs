using Shop.Models;

namespace Shop.Data;

public interface IOrderRepository
{
    Order Save(Order order);

    Order? Find(long id);
}
