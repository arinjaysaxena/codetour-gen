from fastapi import APIRouter, HTTPException

from app.models import Item
from app.services.order_service import service

router = APIRouter()


@router.post("/")
def create_order(customer: str, sku: str, quantity: int = 1) -> dict[str, int]:
    order = service.place(customer, [Item(sku, quantity)])
    return {"id": order.id}


@router.get("/{order_id}")
def read_order(order_id: int) -> dict[str, object]:
    order = service.find(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="order not found")
    return {"id": order.id, "customer": order.customer, "quantity": order.total_quantity()}
