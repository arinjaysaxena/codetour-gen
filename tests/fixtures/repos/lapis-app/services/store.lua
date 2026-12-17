local Store = {}

local tables = { orders = {}, customers = {} }
local counter = 0

function Store.next_id()
  counter = counter + 1
  return counter
end

function Store.put(name, id, record)
  tables[name][id] = record
  return record
end

function Store.get(name, id)
  return tables[name][id]
end

function Store.all(name)
  local out = {}
  for _, record in pairs(tables[name]) do
    out[#out + 1] = record
  end
  return out
end

return Store
