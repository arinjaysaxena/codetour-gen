module Shop
  module OrderRepository
    def save(_order)
      raise NotImplementedError
    end

    def find(_id)
      raise NotImplementedError
    end
  end
end
