package Shop::Model::Base;
# Shared behaviour of the model classes: a numeric id and a constructor.
use strict;
use warnings;

my $last_id = 0;

sub new {
    my ($class, %args) = @_;
    my $self = bless {%args}, $class;
    $self->{id} //= ++$last_id;
    return $self;
}

sub id { return $_[0]{id} }

1;
