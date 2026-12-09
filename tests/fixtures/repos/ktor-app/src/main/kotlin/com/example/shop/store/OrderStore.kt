package com.example.shop.store

import com.example.shop.model.Order

interface OrderStore {
    fun save(order: Order): Order

    fun find(id: Long): Order?
}
