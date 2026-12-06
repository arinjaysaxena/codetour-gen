package store

type Order struct {
	ID       int
	Customer string
	Quantity int
}

type Store interface {
	Insert(o Order) int
	Get(id int) (Order, bool)
}
