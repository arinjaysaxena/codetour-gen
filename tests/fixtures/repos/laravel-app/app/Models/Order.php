<?php

namespace App\Models;

class Order
{
    public function __construct(
        public readonly int $id,
        public readonly string $customer,
        public readonly float $total,
    ) {
    }
}
