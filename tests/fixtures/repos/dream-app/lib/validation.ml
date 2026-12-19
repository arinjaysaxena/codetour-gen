(* Checks applied before an order is accepted. *)
open Models

exception Invalid_order of string

let check_item (i : item) =
  if i.quantity <= 0 then raise (Invalid_order ("bad quantity for " ^ i.sku))
  else if i.unit_price < 0 then raise (Invalid_order ("bad price for " ^ i.sku))

let check_order (o : order) =
  if o.items = [] then raise (Invalid_order "empty order");
  List.iter check_item o.items;
  o
