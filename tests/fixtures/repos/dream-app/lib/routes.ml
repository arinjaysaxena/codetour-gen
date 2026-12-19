(* HTTP handlers and the route table. *)
let order_json (o : Models.order) =
  `Assoc
    [ ("id", `Int o.id);
      ("status", `String (Models.describe_status o.status));
      ("total", `String (Orders.total_label o)) ]

let show_order request =
  match int_of_string_opt (Dream.param request "id") with
  | None -> Dream.empty `Bad_Request
  | Some id -> (
      match Orders.lookup id with
      | None -> Dream.empty `Not_Found
      | Some o -> Dream.json (Yojson.Safe.to_string (order_json o)))

let create_order request =
  let open Lwt.Syntax in
  let* _body = Dream.body request in
  match Orders.place [ { sku = "A-1"; quantity = 1; unit_price = 500 } ] with
  | o -> Dream.json (Yojson.Safe.to_string (order_json o))
  | exception Validation.Invalid_order msg -> Dream.json ~status:`Bad_Request msg

let pay_order request =
  match int_of_string_opt (Dream.param request "id") with
  | None -> Dream.empty `Bad_Request
  | Some id -> (
      match Orders.pay id with
      | Ok o -> Dream.json (Yojson.Safe.to_string (order_json o))
      | Error msg -> Dream.json ~status:`Not_Found msg)

let router =
  Dream.router
    [ Dream.get "/orders/:id" show_order;
      Dream.post "/orders" create_order;
      Dream.post "/orders/:id/pay" pay_order ]
