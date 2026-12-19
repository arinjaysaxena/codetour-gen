(* Wire the router into a Dream server. *)
let run ~port = Dream.run ~port @@ Dream.logger @@ Routes.router
