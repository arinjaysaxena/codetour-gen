defmodule Shop.Orders.Order do
  @moduledoc "An order and its line items."

  @enforce_keys [:customer]
  defstruct [:id, :customer, items: []]

  @type t :: %__MODULE__{id: integer() | nil, customer: String.t(), items: [map()]}

  def total(%__MODULE__{items: items}) do
    Enum.reduce(items, 0, fn item, sum -> sum + item.price * item.quantity end)
  end
end
