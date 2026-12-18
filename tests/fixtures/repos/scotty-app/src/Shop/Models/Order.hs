module Shop.Models.Order
  ( Order (..)
  , Priced (..)
  , mkOrder
  , validate
  ) where

import Shop.Util.Money (formatCents)

-- | Things that have a price in cents.
class Priced a where
  priceCents :: a -> Int
  describe :: a -> String
  describe x = formatCents (priceCents x)

-- | An order placed by a customer.
data Order = Order
  { orderId :: Int
  , customer :: String
  , totalCents :: Int
  } deriving (Show, Eq)

instance Priced Order where
  priceCents = totalCents

-- | Build an order, assigning the identifier later.
mkOrder :: String -> Int -> Order
mkOrder name cents = Order { orderId = 0, customer = name, totalCents = cents }

-- | Reject orders without a customer or a positive total.
validate :: Order -> Either String Order
validate order
  | null (customer order) = Left "customer is required"
  | totalCents order <= 0 = Left "total must be positive"
  | otherwise = Right order
