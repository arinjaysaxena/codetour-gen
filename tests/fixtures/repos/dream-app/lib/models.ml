(* Domain types. *)
type status = Pending | Paid | Shipped

type item = { sku : string; quantity : int; unit_price : int }

type order = { id : int; items : item list; status : status }

class virtual priced = object
  method virtual total : int
end

class order_pricing (o : order) = object
  inherit priced
  method total = List.fold_left (fun acc i -> acc + (i.quantity * i.unit_price)) 0 o.items
end

let describe_status = function
  | Pending -> "pending"
  | Paid -> "paid"
  | Shipped -> "shipped"

let total (o : order) : int = (new order_pricing o)#total
