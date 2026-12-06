package orders

import (
	"errors"
	"strconv"

	"example.com/shop/internal/store"
)

type Service struct {
	store store.Store
}

func NewService(s store.Store) *Service {
	return &Service{store: s}
}

func (s *Service) Place(customer, quantity string) (int, error) {
	n, err := strconv.Atoi(quantity)
	if err != nil || n < 1 {
		return 0, errors.New("quantity must be a positive integer")
	}
	return s.store.Insert(store.Order{Customer: customer, Quantity: n}), nil
}
