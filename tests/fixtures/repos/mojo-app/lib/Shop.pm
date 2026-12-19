package Shop;
# The application class: loads the model and declares the routes.
use Mojo::Base 'Mojolicious', -signatures;

use Shop::Model::Store;

sub startup ($self) {
    $self->helper(store => sub { state $store = Shop::Model::Store->new });

    my $r = $self->routes;
    $r->get('/orders/:id')->to('orders#show');
    $r->post('/orders')->to('orders#create');
    $r->post('/orders/:id/pay')->to('orders#pay');
}

1;
