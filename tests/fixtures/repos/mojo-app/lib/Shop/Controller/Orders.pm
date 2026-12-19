package Shop::Controller::Orders;
# HTTP handlers: translate requests into order use cases and answer with JSON.
use Mojo::Base 'Mojolicious::Controller', -signatures;

use Shop::Model::Order;
use Shop::Util qw(cents_to_string);

sub show ($self) {
    my $order = $self->store->find($self->param('id'));
    return $self->reply->not_found unless $order;
    return $self->render(json => $self->_present($order));
}

sub create ($self) {
    my $order = Shop::Model::Order->new(items => $self->req->json->{items} // []);
    $self->store->insert($order);
    return $self->render(json => $self->_present($order), status => 201);
}

sub pay ($self) {
    my $order = $self->store->find($self->param('id'));
    return $self->reply->not_found unless $order;
    $order->pay;
    return $self->render(json => $self->_present($order));
}

sub _present ($self, $order) {
    return {
        id     => $order->id,
        status => $order->status,
        total  => cents_to_string($order->total),
    };
}

1;
