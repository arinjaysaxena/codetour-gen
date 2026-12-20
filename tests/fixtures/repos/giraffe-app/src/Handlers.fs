module Shop.Handlers

open Giraffe
open Microsoft.AspNetCore.Http
open Shop
open Shop.OrderService

let private store: IOrderStore = MemoryOrderStore()

let createOrder: HttpHandler =
    fun next ctx ->
        task {
            let! lines = ctx.BindJsonAsync<Line list>()
            match place store "guest" lines with
            | Ok order -> return! json order next ctx
            | Error _ -> return! RequestErrors.BAD_REQUEST "invalid order" next ctx
        }

let getOrder (id: int) : HttpHandler =
    fun next ctx ->
        match find store id with
        | Some order -> json {| order = order; total = describe order |} next ctx
        | None -> RequestErrors.NOT_FOUND "no such order" next ctx

let health: HttpHandler = fun next ctx -> text "ok" next ctx
