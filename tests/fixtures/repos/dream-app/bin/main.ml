(* Entry point: read the port from the environment and start the server. *)
let port () =
  match Sys.getenv_opt "PORT" with
  | Some p -> (try int_of_string p with Failure _ -> 8080)
  | None -> 8080

let () = Shop.Server.run ~port:(port ())
