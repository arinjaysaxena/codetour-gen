package com.example.shop;

public class Order {
    private final long id;
    private final String customer;
    private final int quantity;

    public Order(long id, String customer, int quantity) {
        this.id = id;
        this.customer = customer;
        this.quantity = quantity;
    }

    public long getId() { return id; }
    public String getCustomer() { return customer; }
    public int getQuantity() { return quantity; }
}
