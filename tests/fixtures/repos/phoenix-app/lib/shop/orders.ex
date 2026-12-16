defmodule Shop.Orders do
  @moduledoc "The orders context: validates and places orders, then looks them up."

  alias Shop.Orders.Order
  alias Shop.Store.Memory

  @spec place_order(map()) :: {:ok, Order.t()} | {:error, String.t()}
  def place_order(attrs) do
    with {:ok, order} <- build(attrs),
         :ok <- validate(order) do
      Memory.insert(order)
    end
  end

  def get_order(id) do
    case Memory.fetch(id) do
      {:ok, order} -> {:ok, order}
      :error -> {:error, "order #{id} not found"}
    end
  end

  defp build(%{"customer" => customer} = attrs) do
    {:ok, %Order{customer: customer, items: Map.get(attrs, "items", [])}}
  end

  defp build(_attrs), do: {:error, "customer is required"}

  defp validate(%Order{items: []}), do: {:error, "an order needs at least one item"}

  defp validate(%Order{} = order) do
    if Order.total(order) > 0, do: :ok, else: {:error, "an order must not be free"}
  end
end
