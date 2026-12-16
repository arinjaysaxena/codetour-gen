package com.example.shop

import cats.effect.IO
import com.example.shop.service.OrderService
import org.http4s.HttpRoutes
import org.http4s.dsl.io.*

object Routes:

  object LongVar:
    def unapply(raw: String): Option[Long] = raw.toLongOption

  def orders(service: OrderService): HttpRoutes[IO] =
    HttpRoutes.of[IO] {
      case POST -> Root / "orders" =>
        Ok(service.place("guest", Nil).fold(identity, _.toString))
      case GET -> Root / "orders" / LongVar(id) =>
        service.lookup(id) match
          case Some(order) => Ok(order.toString)
          case None        => NotFound()
    }
