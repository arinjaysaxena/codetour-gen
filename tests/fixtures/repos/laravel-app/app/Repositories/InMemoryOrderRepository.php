<?php

namespace App\Repositories;

use App\Models\Order;

class InMemoryOrderRepository implements OrderRepository
{
    /** @var array<int, Order> */
    private array $orders = [];

    public function save(Order $order): Order
    {
        $this->orders[$order->id] = $order;

        return $order;
    }

    public function find(int $id): ?Order
    {
        return $this->orders[$id] ?? null;
    }
}
