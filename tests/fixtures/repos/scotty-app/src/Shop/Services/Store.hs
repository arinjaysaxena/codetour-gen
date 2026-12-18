module Shop.Services.Store
  ( Store
  , emptyStore
  , insertOrder
  , findOrder
  , orderCount
  ) where

import qualified Data.Map.Strict as Map
import Shop.Models.Order (Order (..))

-- | In-memory order storage keyed by identifier.
data Store = Store
  { nextId :: Int
  , orders :: Map.Map Int Order
  }

emptyStore :: Store
emptyStore = Store { nextId = 1, orders = Map.empty }

-- | Store an order under a fresh identifier.
insertOrder :: Order -> Store -> (Order, Store)
insertOrder order store = (saved, store { nextId = nextId store + 1, orders = Map.insert key saved (orders store) })
  where
    key = nextId store
    saved = order { orderId = key }

findOrder :: Int -> Store -> Maybe Order
findOrder key store = Map.lookup key (orders store)

orderCount :: Store -> Int
orderCount = Map.size . orders
