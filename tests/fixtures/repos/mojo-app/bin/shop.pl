#!/usr/bin/env perl
# Starts the Mojolicious application with whatever command line it is given.
use strict;
use warnings;

use FindBin qw($Bin);
use lib "$Bin/../lib";

use Mojolicious::Commands;

Mojolicious::Commands->start_app('Shop');
