module Shop.Services.OrderService
  ( OrderService
  , newService
  , placeOrder
  , lookupOrder
  , countOrders
  ) where

import Control.Concurrent.MVar (MVar, modifyMVar, newMVar, readMVar)
import Shop.Models.Order (Order, mkOrder, validate)
import Shop.Services.Store

-- | The order workflow: validate, then store.
newtype OrderService = OrderService (MVar Store)

newService :: IO OrderService
newService = OrderService <$> newMVar emptyStore

-- | Validate a new order and keep it.
placeOrder :: OrderService -> String -> Int -> IO (Either String Order)
placeOrder (OrderService ref) name cents =
  case validate (mkOrder name cents) of
    Left problem -> pure (Left problem)
    Right order -> modifyMVar ref $ \store ->
      let (saved, store') = insertOrder order store
       in pure (store', Right saved)

lookupOrder :: OrderService -> Int -> IO (Maybe Order)
lookupOrder (OrderService ref) key = findOrder key <$> readMVar ref

countOrders :: OrderService -> IO Int
countOrders (OrderService ref) = orderCount <$> readMVar ref
