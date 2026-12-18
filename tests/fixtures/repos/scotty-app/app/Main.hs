module Main (main) where

import Shop.Routes (runServer)

-- | Start the HTTP server on the default port.
main :: IO ()
main = runServer 3000
