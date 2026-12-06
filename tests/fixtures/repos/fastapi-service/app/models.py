from dataclasses import dataclass, field


@dataclass
class Item:
    sku: str
    quantity: int


@dataclass
class Order:
    id: int
    customer: str
    items: list[Item] = field(default_factory=list)

    def total_quantity(self) -> int:
        return sum(i.quantity for i in self.items)
