package com.example.shop.store

import com.example.shop.model.Order

import scala.collection.concurrent.TrieMap

class InMemoryOrderStore extends OrderStore:
  private val orders = TrieMap.empty[Long, Order]

  def save(order: Order): Order =
    orders.put(order.id, order)
    order

  def find(id: Long): Option[Order] = orders.get(id)
