<?php

namespace App\Http\Controllers;

use App\Models\Order;
use App\Services\OrderService;

class OrderController
{
    public function __construct(private OrderService $service)
    {
    }

    public function store(string $customer, float $total): Order
    {
        return $this->service->place($customer, $total);
    }

    public function show(int $id): ?Order
    {
        return $this->service->lookup($id);
    }
}
