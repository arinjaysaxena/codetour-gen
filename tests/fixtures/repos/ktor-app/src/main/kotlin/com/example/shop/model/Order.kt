package com.example.shop.model

data class Order(
    val id: Long,
    val customer: String,
    val total: Double,
)

enum class OrderStatus {
    OPEN,
    PAID,
    SHIPPED,
}
