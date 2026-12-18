module Shop.Util.Money (formatCents) where

-- | Render an amount in cents as dollars, for example @1250@ as @$12.50@.
formatCents :: Int -> String
formatCents cents = "$" ++ show dollars ++ "." ++ pad remainder
  where
    (dollars, remainder) = cents `divMod` 100
    pad n
      | n < 10 = '0' : show n
      | otherwise = show n
