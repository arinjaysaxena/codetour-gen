package Shop::Util;
# Small helpers shared by the controllers and the models.
use strict;
use warnings;

use Exporter 'import';
our @EXPORT_OK = qw(sum cents_to_string);

sub sum {
    my $total = 0;
    $total += $_ for @_;
    return $total;
}

sub cents_to_string {
    my ($cents) = @_;
    return sprintf '%d.%02d', int($cents / 100), $cents % 100;
}

1;
