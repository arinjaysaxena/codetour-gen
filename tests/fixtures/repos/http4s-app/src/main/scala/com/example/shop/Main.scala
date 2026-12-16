package com.example.shop

import cats.effect.{ExitCode, IO, IOApp}
import com.comcast.ip4s.*
import com.example.shop.service.OrderService
import com.example.shop.store.InMemoryOrderStore
import org.http4s.ember.server.EmberServerBuilder

object Main extends IOApp:

  def run(args: List[String]): IO[ExitCode] =
    val service = OrderService(InMemoryOrderStore())
    EmberServerBuilder
      .default[IO]
      .withPort(port"8080")
      .withHttpApp(Routes.orders(service).orNotFound)
      .build
      .useForever
