package com.example.shop.store

import com.example.shop.model.Order

trait OrderStore:
  def save(order: Order): Order
  def find(id: Long): Option[Order]
