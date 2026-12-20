module Shop.Money

/// Shown on invoices and in the API.
let format (amount: decimal) : string = sprintf "%.2f EUR" amount

let lineTotal (line: Shop.Line) : decimal = decimal line.Quantity * line.UnitPrice

let orderTotal (lines: Shop.Line list) : decimal = lines |> List.sumBy lineTotal

let private rounding (amount: decimal) = System.Math.Round(amount, 2)

let withVat (amount: decimal) : decimal = rounding (amount * 1.19m)
