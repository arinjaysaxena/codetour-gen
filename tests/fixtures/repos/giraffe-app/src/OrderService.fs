module Shop.OrderService

open Shop
open Shop.Money

/// Why an order could not be placed.
type PlaceError =
    | EmptyOrder
    | UnknownCustomer of string

let private validate (customer: string) (lines: Line list) : Result<unit, PlaceError> =
    if List.isEmpty lines then Error EmptyOrder
    elif System.String.IsNullOrWhiteSpace customer then Error(UnknownCustomer customer)
    else Ok()

/// Stores a new pending order and returns it.
let place (store: IOrderStore) (customer: string) (lines: Line list) : Result<Order, PlaceError> =
    match validate customer lines with
    | Error e -> Error e
    | Ok() ->
        let id = (store.All() |> List.length) + 1
        let order =
            { Id = id
              Customer = customer
              Lines = lines
              Status = Pending }
        store.Save order
        Ok order

let find (store: IOrderStore) (id: int) : Order option = store.Get id

/// The order's total with VAT, ready for display.
let describe (order: Order) : string =
    orderTotal order.Lines |> withVat |> format
