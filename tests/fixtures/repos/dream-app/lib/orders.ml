(* Order use cases: place, look up and pay. *)
open Models

let place items =
  let o = Store.insert items in
  Validation.check_order o |> ignore;
  o

let total_label o = Util.cents_to_string (Models.total o)

let pay id =
  match Store.update_status id Paid with
  | None -> Error "no such order"
  | Some o -> Ok o

let lookup id = Store.find id
