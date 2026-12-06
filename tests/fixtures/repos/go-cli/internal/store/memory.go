package store

type Memory struct {
	next   int
	orders map[int]Order
}

func NewMemory() *Memory {
	return &Memory{next: 1, orders: map[int]Order{}}
}

func (m *Memory) Insert(o Order) int {
	o.ID = m.next
	m.next++
	m.orders[o.ID] = o
	return o.ID
}

func (m *Memory) Get(id int) (Order, bool) {
	o, ok := m.orders[id]
	return o, ok
}
