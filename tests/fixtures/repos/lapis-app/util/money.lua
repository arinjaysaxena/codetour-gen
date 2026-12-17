local Money = {}

function Money.round(amount)
  return math.floor(amount * 100 + 0.5) / 100
end

function Money.format(amount, currency)
  return string.format("%.2f %s", amount, currency)
end

return Money
