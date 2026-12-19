from __future__ import annotations

from codetour.parse import RefKind, SymbolKind
from tests.parse.conftest import Parse, refs, symbol

SOURCE = """\
#!/usr/bin/perl
use strict;
use warnings;
use Foo::Bar qw(baz);
use lib 'lib';
use lib "$FindBin::Bin/../lib";
use parent -norequire, 'Shop::Base';
use base qw(Exporter Shop::Mixin);
require Shop::Loader;
require "x/helper.pl";

package Shop::Order;
use parent 'Shop::Base';
our @ISA = ('Shop::Legacy');

sub new {
    my ($class, %args) = @_;
    return bless {%args}, $class;
}

sub total {
    my $self = shift;
    $self->_sum(1);
    Shop::Util::fmt(2);
    helper(3);
    print "x";
    return Shop::Order->new(1);
}

sub _sum { return 1 }

package Shop::Line {
    sub price { return 1 }
}

package main;

sub run { $obj->save; &cleanup; push @list, 1 }
run() unless caller;
"""


def test_a_package_is_a_class_named_by_its_last_component(perl: Parse) -> None:
    result = perl(SOURCE)
    assert symbol(result, "Order").kind is SymbolKind.CLASS
    assert symbol(result, "Line").kind is SymbolKind.CLASS
    assert symbol(result, "main").kind is SymbolKind.CLASS
    assert symbol(result, "Order").signature == "package Shop::Order;"


def test_subs_are_methods_of_the_package_that_precedes_them(perl: Parse) -> None:
    result = perl(SOURCE)
    for name in ("Order.new", "Order.total", "Order._sum", "Line.price", "main.run"):
        assert symbol(result, name).kind is SymbolKind.METHOD
    assert symbol(result, "Order.total").parent == "Order"
    # a package statement owns everything up to the next one
    assert symbol(result, "Order").end_line == symbol(result, "Order._sum").end_line
    assert symbol(result, "main").end_line == len(SOURCE.splitlines())


def test_subs_outside_any_package_are_functions(perl: Parse) -> None:
    result = perl("sub helper { 1 }\nsub _private { 2 }\n")
    assert symbol(result, "helper").kind is SymbolKind.FUNCTION
    assert symbol(result, "helper").exported
    assert not symbol(result, "_private").exported


def test_use_and_require_are_imports_but_pragmas_are_not(perl: Parse) -> None:
    imports = {(r.name, r.module) for r in refs(perl(SOURCE), RefKind.IMPORT)}
    assert ("Foo::Bar", "Foo::Bar") in imports
    assert ("Shop::Loader", "Shop::Loader") in imports
    assert ("x/helper.pl", "x/helper.pl") in imports
    assert not {n for n, _ in imports} & {"strict", "warnings", "parent", "base"}


def test_use_lib_is_an_import_that_carries_the_directory(perl: Parse) -> None:
    libs = [r.module for r in refs(perl(SOURCE), RefKind.IMPORT) if r.name == "lib"]
    assert libs == ["lib", "$FindBin::Bin/../lib"]


def test_parent_base_and_isa_name_the_base_classes(perl: Parse) -> None:
    result = perl(SOURCE)
    bases = [(r.name, r.enclosing) for r in refs(result, RefKind.EXTENDS)]
    assert ("Shop::Base", None) in bases
    assert ("Exporter", None) in bases
    assert ("Shop::Mixin", None) in bases
    assert ("Shop::Base", "Order") in bases
    assert ("Shop::Legacy", "Order") in bases
    # the packages ``use parent`` names are loaded too
    imported = {r.name for r in refs(result, RefKind.IMPORT)}
    assert {"Shop::Base", "Exporter", "Shop::Mixin"} <= imported


def test_moo_extends_and_with(perl: Parse) -> None:
    result = perl("package A;\nuse Moo;\nextends 'Shop::Base';\nwith 'Shop::Role', 'Other';\n")
    assert [r.name for r in refs(result, RefKind.EXTENDS)] == ["Shop::Base"]
    assert sorted(r.name for r in refs(result, RefKind.IMPLEMENTS)) == ["Other", "Shop::Role"]


def test_calls_carry_the_package_or_object_they_are_made_on(perl: Parse) -> None:
    calls = {(r.name, r.receiver) for r in refs(perl(SOURCE), RefKind.CALL)}
    assert ("_sum", "self") in calls  # $self->_sum
    assert ("fmt", "Shop::Util") in calls  # Shop::Util::fmt(2)
    assert ("helper", None) in calls
    assert ("new", "Shop::Order") in calls
    assert ("save", "obj") in calls
    assert ("cleanup", None) in calls  # &cleanup
    assert ("run", None) in calls


def test_builtins_are_not_calls(perl: Parse) -> None:
    names = {r.name for r in refs(perl(SOURCE), RefKind.CALL)}
    assert not names & {"print", "bless", "push", "shift", "caller", "return"}


def test_class_method_new_is_an_instantiation(perl: Parse) -> None:
    result = perl(SOURCE)
    assert [(r.name, r.enclosing) for r in refs(result, RefKind.INSTANTIATE)] == [
        ("Shop::Order", "Order.total")
    ]


def test_self_like_receivers(perl: Parse) -> None:
    result = perl(
        "package A;\nsub f { my $class = shift; $class->g; __PACKAGE__->h; shift->i; $self->j }\n"
    )
    assert {(r.name, r.receiver) for r in refs(result, RefKind.CALL)} == {
        ("g", "cls"),
        ("h", "self"),
        ("i", "self"),
        ("j", "self"),
    }


def test_dynamic_method_names_are_not_calls(perl: Parse) -> None:
    result = perl("package A;\nsub f { $o->$name(1); $o->real }\n")
    assert [r.name for r in refs(result, RefKind.CALL)] == ["real"]


def test_syntax_errors_are_reported_without_failing(perl: Parse) -> None:
    assert perl("sub f { 1 \n").has_syntax_errors
    assert not perl(SOURCE).has_syntax_errors
