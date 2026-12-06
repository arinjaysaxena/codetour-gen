from app.db import OrderRepo, repo
from app.models import Item, Order


class OrderService:
    def __init__(self, orders: OrderRepo) -> None:
        self.orders = orders
        self._next_id = 1

    def place(self, customer: str, items: list[Item]) -> Order:
        if not items:
            raise ValueError("an order needs at least one item")
        order = Order(id=self._next_id, customer=customer, items=items)
        self._next_id += 1
        return self.orders.save(order)

    def find(self, order_id: int) -> Order | None:
        return self.orders.get(order_id)


service = OrderService(repo)
