{-# LANGUAGE OverloadedStrings #-}

module Shop.Routes (runServer, routes) where

import Control.Monad.IO.Class (liftIO)
import Data.Text.Lazy (pack)
import Network.HTTP.Types.Status (status404, status422)
import Shop.Models.Order (Order (..), describe)
import Shop.Services.OrderService
import Shop.Util.Money (formatCents)
import Web.Scotty

-- | HTTP surface of the shop.
routes :: OrderService -> ScottyM ()
routes service = do
  get "/" $ do
    n <- liftIO (countOrders service)
    text (pack (show n ++ " orders"))

  post "/orders" $ do
    name <- param "customer"
    cents <- param "cents"
    result <- liftIO (placeOrder service name cents)
    case result of
      Left problem -> status status422 >> text (pack problem)
      Right order -> json (orderId order, formatCents (totalCents order))

  get "/orders/:id" $ do
    key <- param "id"
    found <- liftIO (lookupOrder service key)
    case found of
      Nothing -> status status404
      Just order -> text (pack (describe order))

-- | Build the service and serve the routes.
runServer :: Int -> IO ()
runServer port = do
  service <- newService
  scotty port (routes service)
