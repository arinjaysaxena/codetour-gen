package com.example.shop.service

import com.example.shop.model.{Line, Order}
import com.example.shop.store.OrderStore

class OrderService(store: OrderStore):

  def place(customer: String, lines: List[Line]): Either[String, Order] =
    validate(lines).map { valid =>
      val order = Order(nextId(), customer, valid)
      store.save(order)
    }

  def lookup(id: Long): Option[Order] = store.find(id)

  private def validate(lines: List[Line]): Either[String, List[Line]] =
    if lines.isEmpty then Left("an order needs at least one line")
    else if lines.exists(_.quantity <= 0) then Left("quantities must be positive")
    else Right(lines)

  private def nextId(): Long = System.nanoTime()
