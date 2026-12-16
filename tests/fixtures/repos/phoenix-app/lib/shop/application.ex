defmodule Shop.Application do
  @moduledoc "Starts the supervision tree: the order store and the web endpoint."

  use Application

  alias Shop.Store.Memory

  @impl true
  def start(_type, _args) do
    children = [Memory, ShopWeb.Endpoint]
    Supervisor.start_link(children, strategy: :one_for_one, name: Shop.Supervisor)
  end
end
