class OrdersController < ApplicationController
  def initialize(service = OrderService.new)
    @service = service
  end

  def create
    order = @service.place_order(params[:customer_id], params[:items])
    render json: order.to_h, status: :created
  end

  def show
    order = @service.find_order(params[:id])
    return head(:not_found) if order.nil?

    render json: order.to_h
  end
end
