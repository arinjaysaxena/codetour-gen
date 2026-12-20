module Shop.Program

open Giraffe
open Microsoft.AspNetCore.Builder
open Microsoft.Extensions.DependencyInjection
open Shop.Handlers

let webApp =
    choose
        [ GET >=> route "/health" >=> health
          POST >=> route "/orders" >=> createOrder
          GET >=> routef "/orders/%i" getOrder
          RequestErrors.NOT_FOUND "not found" ]

[<EntryPoint>]
let main args =
    let builder = WebApplication.CreateBuilder args
    builder.Services.AddGiraffe() |> ignore
    let app = builder.Build()
    app.UseGiraffe webApp
    app.Run()
    0
