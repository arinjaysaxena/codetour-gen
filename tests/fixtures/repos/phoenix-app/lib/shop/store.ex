defmodule Shop.Store do
  @moduledoc "Where orders live. Implemented by `Shop.Store.Memory`."

  alias Shop.Orders.Order

  @callback insert(Order.t()) :: {:ok, Order.t()} | {:error, term()}
  @callback fetch(integer()) :: {:ok, Order.t()} | :error
end
