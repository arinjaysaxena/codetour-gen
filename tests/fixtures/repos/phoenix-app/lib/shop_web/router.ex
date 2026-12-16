defmodule ShopWeb.Router do
  use ShopWeb, :router

  pipeline :api do
    plug :accepts, ["json"]
  end

  scope "/api", ShopWeb do
    pipe_through :api

    post "/orders", OrderController, :create
    get "/orders/:id", OrderController, :show
    resources "/customers", CustomerController, only: [:index, :show]
  end
end
