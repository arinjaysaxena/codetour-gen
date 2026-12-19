package Shop::Model::Order;
# An order: items with a price in cents and a status that only moves forward.
use strict;
use warnings;

use parent 'Shop::Model::Base';

use Shop::Util qw(sum);

sub status { return $_[0]{status} // 'pending' }

sub items { return @{ $_[0]{items} // [] } }

sub total {
    my ($self) = @_;
    return sum(map { $_->{quantity} * $_->{unit_price} } $self->items);
}

sub pay {
    my ($self) = @_;
    die "order " . $self->id . " is not pending\n" unless $self->status eq 'pending';
    $self->{status} = 'paid';
    return $self;
}

1;
