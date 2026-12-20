namespace Shop

open System.Collections.Generic

/// Where orders live.
type IOrderStore =
    abstract Get : int -> Order option
    abstract Save : Order -> unit
    abstract All : unit -> Order list

/// A store that keeps orders in memory; enough for tests and demos.
type MemoryOrderStore() =
    let orders = Dictionary<int, Order>()

    member _.Count = orders.Count

    interface IOrderStore with
        member _.Get id =
            match orders.TryGetValue id with
            | true, order -> Some order
            | _ -> None

        member _.Save order = orders[order.Id] <- order

        member _.All() = orders.Values |> List.ofSeq
