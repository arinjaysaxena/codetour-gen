package com.example.shop.model

final case class Line(sku: String, quantity: Int, unitCents: Long):
  def totalCents: Long = quantity * unitCents

final case class Order(id: Long, customer: String, lines: List[Line]):
  def totalCents: Long = lines.map(_.totalCents).sum
