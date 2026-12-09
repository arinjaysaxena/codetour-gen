package com.example.shop

import com.example.shop.service.OrderService
import com.example.shop.store.InMemoryOrderStore
import io.ktor.server.application.Application
import io.ktor.server.engine.embeddedServer
import io.ktor.server.netty.Netty
import io.ktor.server.routing.get
import io.ktor.server.routing.post
import io.ktor.server.routing.routing

fun main() {
    embeddedServer(Netty, port = 8080, module = Application::module).start(wait = true)
}

fun Application.module() {
    val service = OrderService(InMemoryOrderStore())
    routing {
        post("/orders") {
            service.place("anonymous", 10.0)
        }
        get("/orders/{id}") {
            service.lookup(1L)
        }
    }
}
