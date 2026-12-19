package Shop::Model::Store;
# An in-memory order store.
use strict;
use warnings;

use Shop::Model::Order;

sub new { return bless { orders => {} }, shift }

sub insert {
    my ($self, $order) = @_;
    $self->{orders}{ $order->id } = $order;
    return $order;
}

sub find {
    my ($self, $id) = @_;
    return $self->{orders}{$id};
}

sub pending {
    my ($self) = @_;
    return grep { $_->status eq 'pending' } values %{ $self->{orders} };
}

1;
