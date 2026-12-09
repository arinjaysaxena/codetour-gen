<?php

namespace App\Services;

use App\Models\Order;
use App\Repositories\OrderRepository;
use InvalidArgumentException;

class OrderService
{
    private int $nextId = 1;

    public function __construct(private OrderRepository $repository)
    {
    }

    public function place(string $customer, float $total): Order
    {
        if ($total <= 0) {
            throw new InvalidArgumentException('total must be positive');
        }
        $order = new Order($this->nextId++, $customer, $total);

        return $this->repository->save($order);
    }

    public function lookup(int $id): ?Order
    {
        return $this->repository->find($id);
    }
}
