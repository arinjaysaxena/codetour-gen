package com.example.shop.store

import com.example.shop.model.Order

class InMemoryOrderStore : OrderStore {
    private val orders = mutableMapOf<Long, Order>()

    override fun save(order: Order): Order {
        orders[order.id] = order
        return order
    }

    override fun find(id: Long): Order? {
        return orders[id]
    }
}
