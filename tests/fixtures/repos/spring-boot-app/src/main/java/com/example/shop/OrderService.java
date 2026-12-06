package com.example.shop;

import java.util.Optional;
import java.util.concurrent.atomic.AtomicLong;
import org.springframework.stereotype.Service;

@Service
public class OrderService {
    private final OrderRepository repository;
    private final AtomicLong ids = new AtomicLong(1);

    public OrderService(OrderRepository repository) {
        this.repository = repository;
    }

    public Order place(String customer, int quantity) {
        if (quantity < 1) {
            throw new IllegalArgumentException("quantity must be positive");
        }
        return repository.save(new Order(ids.getAndIncrement(), customer, quantity));
    }

    public Optional<Order> find(long id) {
        return repository.findById(id);
    }
}
