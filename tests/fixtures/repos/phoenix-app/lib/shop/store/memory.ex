defmodule Shop.Store.Memory do
  @moduledoc "An in-memory order store backed by an Agent."

  use Agent

  @behaviour Shop.Store

  alias Shop.Orders.Order

  def start_link(_opts) do
    Agent.start_link(fn -> %{} end, name: __MODULE__)
  end

  @impl Shop.Store
  def insert(%Order{} = order) do
    id = next_id()
    stored = %Order{order | id: id}
    Agent.update(__MODULE__, &Map.put(&1, id, stored))
    {:ok, stored}
  end

  @impl Shop.Store
  def fetch(id) do
    case Agent.get(__MODULE__, &Map.get(&1, id)) do
      nil -> :error
      order -> {:ok, order}
    end
  end

  defp next_id do
    Agent.get(__MODULE__, &map_size/1) + 1
  end
end
