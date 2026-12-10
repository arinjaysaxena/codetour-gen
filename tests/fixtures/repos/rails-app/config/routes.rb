Rails.application.routes.draw do
  post "/orders", to: "orders#create"
  get "/orders/:id", to: "orders#show"
  resources :customers, only: [:index, :show]
end
