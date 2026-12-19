(* An in-memory order store. *)
open Models

let table : (int, order) Hashtbl.t = Hashtbl.create 16

let next_id = ref 0

let insert items =
  incr next_id;
  let o = { id = !next_id; items; status = Pending } in
  Hashtbl.replace table o.id o;
  o

let find id = Hashtbl.find_opt table id

let update_status id status =
  match find id with
  | None -> None
  | Some o ->
      let o = { o with status } in
      Hashtbl.replace table id o;
      Some o
