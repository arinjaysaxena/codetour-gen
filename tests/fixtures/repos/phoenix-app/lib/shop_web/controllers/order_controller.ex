defmodule ShopWeb.OrderController do
  use ShopWeb, :controller

  alias Shop.Orders

  def create(conn, params) do
    case Orders.place_order(params) do
      {:ok, order} -> conn |> put_status(:created) |> json(order)
      {:error, reason} -> conn |> put_status(:unprocessable_entity) |> json(%{error: reason})
    end
  end

  def show(conn, %{"id" => id}) do
    case Orders.get_order(String.to_integer(id)) do
      {:ok, order} -> json(conn, order)
      {:error, reason} -> conn |> put_status(:not_found) |> json(%{error: reason})
    end
  end
end
