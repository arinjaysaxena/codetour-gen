package com.example.shop.service

import com.example.shop.model.Order
import com.example.shop.store.OrderStore

class OrderService(private val store: OrderStore) {
    private var nextId = 1L

    fun place(customer: String, total: Double): Order {
        require(total > 0) { "total must be positive" }
        val order = Order(nextId++, customer, total)
        return store.save(order)
    }

    fun lookup(id: Long): Order? {
        return store.find(id)
    }
}
