(* Small helpers shared by the rest of the library. *)
let cents_to_string cents = Printf.sprintf "%d.%02d" (cents / 100) (cents mod 100)

let round_to_cents amount = int_of_float (Float.round (amount *. 100.))

let clamp ~low ~high n = max low (min high n)
