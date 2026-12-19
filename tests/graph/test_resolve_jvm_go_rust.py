from __future__ import annotations

from codetour.graph import Confidence, ResolveStatus
from codetour.graph._go import module_path

from .conftest import MakeRepo

JAVA = {
    "src/main/java/com/shop/web/Controller.java": (
        "package com.shop.web;\n"
        "import com.shop.service.OrderService;\n"
        "import com.shop.service.Missing;\n"
        "import com.shop.util.*;\n"
        "import static com.shop.service.OrderService.create;\n"
        "import static com.shop.service.OrderService.nope;\n"
        "import java.util.List;\n"
        "import org.springframework.stereotype.Service;\n"
        "class Controller {}\n"
    ),
    "src/main/java/com/shop/service/OrderService.java": (
        "package com.shop.service;\nclass OrderService { static void create() {} }\n"
    ),
    "src/main/java/com/shop/util/Strings.java": "package com.shop.util;\nclass Strings {}\n",
    "src/main/java/com/shop/util/Dates.java": "package com.shop.util;\nclass Dates {}\n",
}


def test_java_class_import(make_repo: MakeRepo) -> None:
    repo = make_repo(JAVA)
    r = repo.of("src/main/java/com/shop/web/Controller.java", "OrderService")
    assert r.targets == ("src/main/java/com/shop/service/OrderService.java",)
    assert r.symbol == "OrderService"
    assert r.confidence is Confidence.HIGH


def test_java_static_wildcard_and_external(make_repo: MakeRepo) -> None:
    repo = make_repo(JAVA)
    me = "src/main/java/com/shop/web/Controller.java"
    static = repo.of(me, "create")
    assert static.symbol == "OrderService.create"
    assert static.confidence is Confidence.HIGH
    assert repo.of(me, "nope").confidence is Confidence.MEDIUM
    wildcard = repo.of(me, "*")
    assert wildcard.targets == (
        "src/main/java/com/shop/util/Dates.java",
        "src/main/java/com/shop/util/Strings.java",
    )
    assert wildcard.confidence is Confidence.MEDIUM
    assert repo.of(me, "List").status is ResolveStatus.EXTERNAL
    assert repo.of(me, "Service").status is ResolveStatus.EXTERNAL
    assert repo.of(me, "Missing").status is ResolveStatus.EXTERNAL


GO = {
    "cmd/shop/main.go": (
        'package main\nimport (\n  "fmt"\n  "example.com/shop/internal/orders"\n'
        '  "example.com/shop/internal/ghost"\n  "github.com/spf13/cobra"\n)\nfunc main() {}\n'
    ),
    "internal/orders/service.go": "package orders\nfunc Place() {}\n",
    "internal/orders/service_test.go": "package orders\nfunc TestPlace() {}\n",
    "internal/orders/store.go": "package orders\nfunc Save() {}\n",
}


def test_go_internal_packages_resolve_to_their_files(make_repo: MakeRepo) -> None:
    repo = make_repo(GO, {"go.mod": "module example.com/shop\n\ngo 1.23\n"})
    me = "cmd/shop/main.go"
    orders = repo.of(me, "example.com/shop/internal/orders")
    assert orders.targets == ("internal/orders/service.go", "internal/orders/store.go")
    assert repo.of(me, "example.com/shop/internal/ghost").status is ResolveStatus.UNRESOLVED
    assert repo.of(me, "fmt").status is ResolveStatus.EXTERNAL
    assert repo.of(me, "github.com/spf13/cobra").status is ResolveStatus.EXTERNAL


def test_go_without_go_mod_is_all_external(make_repo: MakeRepo) -> None:
    repo = make_repo(GO)
    assert {r.status for r in repo.imports} == {ResolveStatus.EXTERNAL}


def test_go_mod_module_line() -> None:
    assert module_path('// c\nmodule "example.com/x"\n') == "example.com/x"
    assert module_path("go 1.23\n") is None


RUST = {
    "src/main.rs": "mod db;\nmod routes;\nmod ghost;\nuse std::sync::Arc;\nfn main() {}\n",
    "src/db.rs": "use crate::models::Order;\nuse crate::models::missing_fn;\npub struct Db;\n",
    "src/models.rs": "pub struct Order;\n",
    "src/routes/mod.rs": (
        "use super::db::Db;\nuse self::admin::Panel;\nuse crate::db;\nmod admin;\n"
    ),
    "src/routes/admin.rs": "pub struct Panel;\nuse super::super::models::Order;\n",
    "Cargo.toml": "",
}


def test_rust_mod_declarations_and_crate_paths(make_repo: MakeRepo) -> None:
    repo = make_repo(
        {k: v for k, v in RUST.items() if k != "Cargo.toml"}, {"Cargo.toml": "[package]\n"}
    )
    assert repo.of("src/main.rs", "db").targets == ("src/db.rs",)
    assert repo.of("src/main.rs", "routes").targets == ("src/routes/mod.rs",)
    assert repo.of("src/main.rs", "ghost").status is ResolveStatus.UNRESOLVED
    assert repo.of("src/main.rs", "Arc").status is ResolveStatus.EXTERNAL
    order = repo.of("src/db.rs", "Order")
    assert (order.targets, order.symbol, order.confidence) == (
        ("src/models.rs",),
        "Order",
        Confidence.HIGH,
    )
    assert repo.of("src/db.rs", "missing_fn").confidence is Confidence.MEDIUM


def test_rust_super_self_and_submodules(make_repo: MakeRepo) -> None:
    repo = make_repo(
        {k: v for k, v in RUST.items() if k != "Cargo.toml"}, {"Cargo.toml": "[package]\n"}
    )
    assert repo.of("src/routes/mod.rs", "Db").targets == ("src/db.rs",)
    panel = repo.of("src/routes/mod.rs", "Panel")
    assert panel.targets == ("src/routes/admin.rs",)
    assert panel.symbol == "Panel"
    assert repo.of("src/routes/mod.rs", "db").targets == (
        "src/db.rs",
    )  # `use crate::db;` imports a module
    assert repo.of("src/routes/admin.rs", "Order").targets == ("src/models.rs",)


CSHARP = {
    "src/Web/OrdersController.cs": (
        "using System;\n"
        "using Shop.Services;\n"
        "using static Shop.Util.Strings;\n"
        "using Total = Shop.Models.Money;\n"
        "using Missing = Shop.Models.Nope;\n"
        "namespace Shop.Web;\n"
        "class OrdersController {}\n"
    ),
    "src/Services/OrderService.cs": "namespace Shop.Services;\nclass OrderService {}\n",
    "src/Services/Pricing.cs": "namespace Shop.Services;\nclass Pricing {}\n",
    "src/Util/Strings.cs": "namespace Shop.Util;\nstatic class Strings {}\n",
    "src/Models/Money.cs": "namespace Shop.Models;\nrecord Money(decimal A);\n",
}


def test_csharp_namespace_matches_directory_below_the_root_namespace(make_repo: MakeRepo) -> None:
    repo = make_repo(CSHARP)
    r = repo.of("src/Web/OrdersController.cs", "*", "Shop.Services")
    assert r.targets == ("src/Services/OrderService.cs", "src/Services/Pricing.cs")
    assert r.confidence is Confidence.MEDIUM


def test_csharp_static_using_falls_back_to_the_class_file(make_repo: MakeRepo) -> None:
    repo = make_repo(CSHARP)
    r = repo.of("src/Web/OrdersController.cs", "*", "Shop.Util.Strings")
    assert r.targets == ("src/Util/Strings.cs",)


def test_csharp_alias_binds_one_type_and_unknowns_are_external(make_repo: MakeRepo) -> None:
    repo = make_repo(CSHARP)
    me = "src/Web/OrdersController.cs"
    alias = repo.of(me, "Money")
    assert alias.targets == ("src/Models/Money.cs",)
    assert alias.symbol == "Money"
    assert repo.of(me, "*", "System").status is ResolveStatus.EXTERNAL
    assert repo.of(me, "Nope").status is ResolveStatus.EXTERNAL


KOTLIN = {
    "src/main/kotlin/com/shop/web/Routes.kt": (
        "package com.shop.web\n"
        "import com.shop.service.OrderService\n"
        "import com.shop.service.Missing\n"
        "import com.shop.service.Orders.Line\n"
        "import com.shop.util.*\n"
        "import com.shop.service.helper\n"
        "import kotlinx.coroutines.launch\n"
        "class Routes\n"
    ),
    # The file name does not match the class: Kotlin allows that.
    "src/main/kotlin/com/shop/service/Services.kt": (
        "package com.shop.service\n"
        "class OrderService\n"
        "class Orders {\n"
        "    class Line\n"
        "}\n"
        "fun helper() {}\n"
    ),
    "src/main/kotlin/com/shop/util/Strings.kt": "package com.shop.util\nclass Strings\n",
}
ROUTES = "src/main/kotlin/com/shop/web/Routes.kt"
SERVICES = "src/main/kotlin/com/shop/service/Services.kt"


def test_kotlin_import_finds_the_declaring_file_in_the_package(make_repo: MakeRepo) -> None:
    repo = make_repo(KOTLIN)
    r = repo.of(ROUTES, "OrderService")
    assert r.targets == (SERVICES,)
    assert r.symbol == "OrderService"
    assert r.confidence is Confidence.HIGH
    assert repo.of(ROUTES, "helper").symbol == "helper"


def test_kotlin_nested_class_import_binds_the_member(make_repo: MakeRepo) -> None:
    r = make_repo(KOTLIN).of(ROUTES, "Line")
    assert r.targets == (SERVICES,)
    assert r.symbol == "Orders.Line"


def test_kotlin_wildcard_unknown_and_external(make_repo: MakeRepo) -> None:
    repo = make_repo(KOTLIN)
    wildcard = repo.of(ROUTES, "*", "com.shop.util")
    assert wildcard.targets == ("src/main/kotlin/com/shop/util/Strings.kt",)
    assert wildcard.confidence is Confidence.MEDIUM
    assert repo.of(ROUTES, "Missing").status is ResolveStatus.EXTERNAL
    assert repo.of(ROUTES, "launch").status is ResolveStatus.EXTERNAL


PHP = {
    "src/Http/OrderController.php": (
        "<?php\n"
        "namespace App\\Http;\n"
        "use App\\Services\\OrderService;\n"
        "use App\\Models\\{Order, Missing};\n"
        "use App\\Services\\Pricing as P;\n"
        "use Illuminate\\Support\\Str;\n"
        "class OrderController {}\n"
    ),
    "src/Services/OrderService.php": "<?php\nnamespace App\\Services;\nclass OrderService {}\n",
    "src/Models/Order.php": "<?php\nnamespace App\\Models;\nclass Order {}\n",
    "src/Services/Pricing.php": "<?php\nnamespace App\\Services;\nclass Pricing {}\n",
}
COMPOSER = '{"autoload": {"psr-4": {"App\\\\": "src/"}}}'
CONTROLLER = "src/Http/OrderController.php"


def test_php_psr4_import_is_high_confidence(make_repo: MakeRepo) -> None:
    repo = make_repo(PHP, {"composer.json": COMPOSER})
    r = repo.of(CONTROLLER, "OrderService", "App\\Services")
    assert r.targets == ("src/Services/OrderService.php",)
    assert r.symbol == "OrderService"
    assert r.confidence is Confidence.HIGH
    assert repo.of(CONTROLLER, "Order").targets == ("src/Models/Order.php",)
    aliased = repo.of(CONTROLLER, "Pricing")
    assert aliased.reference.alias == "P"
    assert aliased.targets == ("src/Services/Pricing.php",)


def test_php_unknown_and_vendor_classes_are_external(make_repo: MakeRepo) -> None:
    repo = make_repo(PHP, {"composer.json": COMPOSER})
    assert repo.of(CONTROLLER, "Missing").status is ResolveStatus.EXTERNAL
    assert repo.of(CONTROLLER, "Str").status is ResolveStatus.EXTERNAL


def test_php_without_composer_json_matches_directories_with_medium_confidence(
    make_repo: MakeRepo,
) -> None:
    r = make_repo(PHP).of(CONTROLLER, "Order")
    assert r.targets == ("src/Models/Order.php",)
    assert r.confidence is Confidence.MEDIUM


def test_php_psr4_map_reads_autoload_and_autoload_dev() -> None:
    from codetour.graph._php import psr4_map

    text = (
        '{"autoload": {"psr-4": {"App\\\\": ["app/", "lib/"]}},'
        ' "autoload-dev": {"psr-4": {"Tests\\\\": "tests/"}}}'
    )
    assert psr4_map(text) == {"App": ["app", "lib"], "Tests": ["tests"]}
    assert psr4_map("not json") == {}


RUBY = {
    "app/services/order_service.rb": (
        'require_relative "../models/order"\n'
        'require_relative "../models/missing"\n'
        'require "shop/pricing"\n'
        'require "json"\n'
        "class OrderService; end\n"
    ),
    "app/models/order.rb": "class Order; end\n",
    "lib/shop/pricing.rb": "module Pricing; end\n",
}
SERVICE = "app/services/order_service.rb"


def test_ruby_require_relative_resolves_against_the_importing_file(make_repo: MakeRepo) -> None:
    repo = make_repo(RUBY)
    r = repo.of(SERVICE, "../models/order")
    assert r.targets == ("app/models/order.rb",)
    assert r.confidence is Confidence.HIGH
    assert r.is_module
    assert repo.of(SERVICE, "../models/missing").status is ResolveStatus.UNRESOLVED


def test_ruby_require_searches_the_load_path_and_leaves_gems_external(
    make_repo: MakeRepo,
) -> None:
    repo = make_repo(RUBY)
    assert repo.of(SERVICE, "shop/pricing").targets == ("lib/shop/pricing.rb",)
    assert repo.of(SERVICE, "json").status is ResolveStatus.EXTERNAL


SWIFT_REPO = {
    "Sources/App/routes.swift": "import Shop\nimport Vapor\nimport App\nimport Tool\n",
    "Sources/Shop/Order.swift": "struct Order {}\n",
    "Sources/Shop/Service.swift": "struct Service {}\n",
    "Tests/ShopTests/ShopTests.swift": "struct T {}\n",
    "Loose/Tool/Tool.swift": "struct Tool {}\n",
}
SWIFT_ROUTES = "Sources/App/routes.swift"


def test_swift_import_binds_every_file_of_the_target(make_repo: MakeRepo) -> None:
    repo = make_repo(SWIFT_REPO)
    r = repo.of(SWIFT_ROUTES, "*", "Shop")
    assert r.targets == ("Sources/Shop/Order.swift", "Sources/Shop/Service.swift")
    assert r.confidence is Confidence.HIGH


def test_swift_import_of_a_plain_directory_is_medium_and_system_modules_are_external(
    make_repo: MakeRepo,
) -> None:
    repo = make_repo(SWIFT_REPO)
    loose = repo.of(SWIFT_ROUTES, "*", "Tool")
    assert loose.targets == ("Loose/Tool/Tool.swift",)
    assert loose.confidence is Confidence.MEDIUM
    assert repo.of(SWIFT_ROUTES, "*", "Vapor").status is ResolveStatus.EXTERNAL
    assert (
        repo.of(SWIFT_ROUTES, "*", "App").status is ResolveStatus.EXTERNAL
    )  # only the importer itself


CPP_REPO = {
    "src/app/main.cpp": (
        '#include "order.h"\n#include "util/log.h"\n#include "util/clock.h"\n'
        "#include <shop/model.h>\n#include <vector>\n#include <stdio.h>\n"
        '#include "../missing.h"\n#include "other.h"\n'
    ),
    "src/app/order.h": "struct Order {};\n",
    "src/app/order.cpp": '#include "order.h"\n',
    "util/log.h": "void log_it();\n",
    "util/log.c": "void log_it() {}\n",
    "include/shop/model.h": "struct Model {};\n",
    "libs/a/util/clock.h": "int now();\n",
    "libs/b/util/clock.h": "int now();\n",
    "third/deep/other.h": "int other();\n",
}
CPP_MAIN = "src/app/main.cpp"


def test_cpp_include_next_to_the_includer_binds_header_and_implementation(
    make_repo: MakeRepo,
) -> None:
    repo = make_repo(CPP_REPO)
    r = repo.of(CPP_MAIN, "*", "order.h")
    assert r.targets == ("src/app/order.h", "src/app/order.cpp")
    assert r.confidence is Confidence.HIGH


def test_cpp_include_directories_and_unmirrored_implementations(make_repo: MakeRepo) -> None:
    repo = make_repo(CPP_REPO)
    log = repo.of(CPP_MAIN, "*", "util/log.h")
    assert log.targets == ("util/log.h", "util/log.c")
    model = repo.of(CPP_MAIN, "*", "<shop/model.h>")
    assert model.targets == ("include/shop/model.h",)
    assert model.confidence is Confidence.HIGH


def test_cpp_suffix_match_is_medium_and_ambiguity_is_reported(make_repo: MakeRepo) -> None:
    repo = make_repo(CPP_REPO)
    other = repo.of(CPP_MAIN, "*", "other.h")
    assert other.targets == ("third/deep/other.h",)
    assert other.confidence is Confidence.MEDIUM
    clock = repo.of(CPP_MAIN, "*", "util/clock.h")
    assert clock.status is ResolveStatus.UNRESOLVED
    assert "ambiguous" in (clock.note or "")


def test_cpp_system_headers_are_external_and_missing_relative_ones_unresolved(
    make_repo: MakeRepo,
) -> None:
    repo = make_repo(CPP_REPO)
    assert repo.of(CPP_MAIN, "*", "<vector>").status is ResolveStatus.EXTERNAL
    assert repo.of(CPP_MAIN, "*", "<stdio.h>").status is ResolveStatus.EXTERNAL
    assert repo.of(CPP_MAIN, "*", "../missing.h").status is ResolveStatus.UNRESOLVED


SCALA = {
    "src/main/scala/com/shop/web/Routes.scala": (
        "package com.shop.web\n"
        "import com.shop.service.OrderService\n"
        "import com.shop.service.{Orders => Os, Missing}\n"
        "import com.shop.service.Orders.Line\n"
        "import com.shop.util._\n"
        "import scala.collection.mutable\n"
        "class Routes\n"
    ),
    # The file name does not match the class: Scala allows that.
    "src/main/scala/com/shop/service/Services.scala": (
        "package com.shop.service\nclass OrderService\nobject Orders {\n  class Line\n}\n"
    ),
    "src/main/scala/com/shop/util/Strings.scala": "package com.shop.util\nobject Strings\n",
}
SCALA_ROUTES = "src/main/scala/com/shop/web/Routes.scala"
SCALA_SERVICES = "src/main/scala/com/shop/service/Services.scala"


def test_scala_import_finds_the_declaring_file_in_the_package(make_repo: MakeRepo) -> None:
    repo = make_repo(SCALA)
    r = repo.of(SCALA_ROUTES, "OrderService")
    assert r.targets == (SCALA_SERVICES,)
    assert r.symbol == "OrderService"
    assert r.confidence is Confidence.HIGH


def test_scala_selector_imports_bind_each_name(make_repo: MakeRepo) -> None:
    repo = make_repo(SCALA)
    assert repo.of(SCALA_ROUTES, "Orders").symbol == "Orders"
    assert repo.of(SCALA_ROUTES, "Missing").status is ResolveStatus.EXTERNAL


def test_scala_member_of_an_object_binds_the_member(make_repo: MakeRepo) -> None:
    r = make_repo(SCALA).of(SCALA_ROUTES, "Line")
    assert r.targets == (SCALA_SERVICES,)
    assert r.symbol == "Orders.Line"


def test_scala_wildcard_and_external(make_repo: MakeRepo) -> None:
    repo = make_repo(SCALA)
    wildcard = repo.of(SCALA_ROUTES, "*", "com.shop.util")
    assert wildcard.targets == ("src/main/scala/com/shop/util/Strings.scala",)
    assert wildcard.confidence is Confidence.MEDIUM
    assert repo.of(SCALA_ROUTES, "mutable").status is ResolveStatus.EXTERNAL


ELIXIR = {
    "lib/shop_web/controllers/order_controller.ex": (
        "defmodule ShopWeb.OrderController do\n"
        "  alias Shop.Orders\n"
        "  alias Shop.{Orders.Order, HTTPClient, Lines}\n"
        "  alias Shop.Billing, as: B\n"
        "  import Ecto.Query\n"
        "  use ShopWeb, :controller\n"
        "end\n"
    ),
    "lib/shop/orders.ex": "defmodule Shop.Orders do\n  def place(a), do: a\nend\n",
    "lib/shop/orders/order.ex": "defmodule Shop.Orders.Order do\n  defstruct [:id]\nend\n",
    "lib/shop/http_client.ex": "defmodule Shop.HTTPClient do\nend\n",
    # Not at its conventional path: found because exactly one file declares it.
    "lib/billing_impl.ex": "defmodule Shop.Billing do\nend\n",
}
ELIXIR_CONTROLLER = "lib/shop_web/controllers/order_controller.ex"


def test_elixir_alias_resolves_to_the_conventional_path(make_repo: MakeRepo) -> None:
    r = make_repo(ELIXIR).of(ELIXIR_CONTROLLER, "Orders", "Shop")
    assert r.targets == ("lib/shop/orders.ex",)
    assert r.symbol == "Orders"
    assert r.confidence is Confidence.HIGH


def test_elixir_multi_alias_binds_every_name(make_repo: MakeRepo) -> None:
    repo = make_repo(ELIXIR)
    assert repo.of(ELIXIR_CONTROLLER, "HTTPClient", "Shop").targets == ("lib/shop/http_client.ex",)
    assert repo.of(ELIXIR_CONTROLLER, "Lines").status is ResolveStatus.EXTERNAL
    # a nested path inside the braces is skipped rather than resolved to the wrong module
    assert not [r for r in repo.imports if r.reference.name == "Order"]


def test_elixir_module_in_an_unconventional_file_is_found_by_declaration(
    make_repo: MakeRepo,
) -> None:
    r = make_repo(ELIXIR).of(ELIXIR_CONTROLLER, "Billing")
    assert r.targets == ("lib/billing_impl.ex",)
    assert r.confidence is Confidence.MEDIUM


def test_elixir_dependencies_are_external(make_repo: MakeRepo) -> None:
    repo = make_repo(ELIXIR)
    assert repo.of(ELIXIR_CONTROLLER, "Query").status is ResolveStatus.EXTERNAL
    assert repo.of(ELIXIR_CONTROLLER, "ShopWeb").status is ResolveStatus.EXTERNAL


def test_elixir_umbrella_apps_prefer_the_closest_module(make_repo: MakeRepo) -> None:
    repo = make_repo(
        {
            "apps/web/lib/web/page.ex": "defmodule Web.Page do\n  alias Web.Layout\nend\n",
            "apps/web/lib/web/layout.ex": "defmodule Web.Layout do\nend\n",
            "apps/docs/lib/web/layout.ex": "defmodule Web.Layout do\nend\n",
        }
    )
    r = repo.of("apps/web/lib/web/page.ex", "Layout")
    assert r.targets == ("apps/web/lib/web/layout.ex",)
    assert r.confidence is Confidence.MEDIUM


def test_elixir_module_paths_are_snake_cased() -> None:
    from codetour.graph._elixir import module_path, snake_case

    assert snake_case("HTTPClient") == "http_client"
    assert snake_case("OrderController") == "order_controller"
    assert module_path("ShopWeb.OrderController") == "shop_web/order_controller.ex"


LUA = {
    "app.lua": (
        'local json = require("lib.json")\n'
        'local Order = require("models.order")\n'
        'local util = require("util")\n'
        'local ok = require "cjson"\n'
        'require("sub.helper")\n'
    ),
    "lib/json.lua": "local M = {}\nreturn M\n",
    "models/order.lua": "local Order = {}\nreturn Order\n",
    "util/init.lua": "local M = {}\nreturn M\n",
    "src/sub/helper.lua": "return {}\n",
    "vendor/rocks/lib/json.lua": "return {}\n",
}


def test_lua_require_maps_dots_to_directories(make_repo: MakeRepo) -> None:
    repo = make_repo(LUA)
    order = repo.of("app.lua", "models.order")
    assert order.targets == ("models/order.lua",)
    assert order.confidence is Confidence.HIGH
    assert order.is_module


def test_lua_require_finds_init_files_and_search_roots(make_repo: MakeRepo) -> None:
    repo = make_repo(LUA)
    assert repo.of("app.lua", "util").targets == ("util/init.lua",)
    assert repo.of("app.lua", "sub.helper").targets == ("src/sub/helper.lua",)
    assert repo.of("app.lua", "lib.json").targets == ("lib/json.lua",)


def test_lua_require_is_relative_to_the_requiring_directory(make_repo: MakeRepo) -> None:
    repo = make_repo(
        {
            "scripts/run.lua": 'local h = require("helper")\n',
            "scripts/helper.lua": "return {}\n",
        }
    )
    assert repo.of("scripts/run.lua", "helper").targets == ("scripts/helper.lua",)


def test_lua_vendored_match_by_suffix_is_medium_confidence(make_repo: MakeRepo) -> None:
    repo = make_repo(
        {
            "main.lua": 'local m = require("widgets.panel")\n',
            "vendor/pkg/lua/widgets/panel.lua": "return {}\n",
        }
    )
    r = repo.of("main.lua", "widgets.panel")
    assert r.targets == ("vendor/pkg/lua/widgets/panel.lua",)
    assert r.confidence is Confidence.MEDIUM


def test_lua_rocks_and_the_standard_library_are_external(make_repo: MakeRepo) -> None:
    repo = make_repo(LUA)
    assert repo.of("app.lua", "cjson").status is ResolveStatus.EXTERNAL


def test_lua_a_module_never_resolves_to_itself(make_repo: MakeRepo) -> None:
    repo = make_repo({"init.lua": 'local self = require("init")\n'})
    assert repo.of("init.lua", "init").status is ResolveStatus.EXTERNAL


DART = {
    "bin/server.dart": (
        "import 'dart:io';\n"
        "import 'package:shop/src/routes.dart';\n"
        "import 'package:shop/src/missing.dart';\n"
        "import 'package:shelf/shelf.dart';\n"
        "import 'package:shop/src/util.dart' as util;\n"
        "import '../lib/src/models.dart';\n"
        "import 'nowhere.dart';\n"
    ),
    "lib/src/routes.dart": "class Routes {}\n",
    "lib/src/util.dart": "String f() => '';\n",
    "lib/src/models.dart": "class M {}\n",
    "packages/other/lib/other.dart": "class Other {}\n",
    "packages/other/bin/run.dart": "import 'package:other/other.dart';\n",
}
DART_CONFIGS = {
    "pubspec.yaml": "name: shop\nversion: 1.0.0\n",
    "packages/other/pubspec.yaml": 'name: "other"\n',
}


def test_dart_package_uris_resolve_through_the_pubspec_name(make_repo: MakeRepo) -> None:
    repo = make_repo(DART, DART_CONFIGS)
    routes = repo.of("bin/server.dart", "package:shop/src/routes.dart")
    assert routes.targets == ("lib/src/routes.dart",)
    assert routes.confidence is Confidence.HIGH
    assert routes.is_module
    aliased = repo.of("bin/server.dart", "package:shop/src/util.dart")
    assert aliased.targets == ("lib/src/util.dart",)
    assert aliased.reference.alias == "util"


def test_dart_packages_of_a_monorepo_resolve_to_their_own_lib(make_repo: MakeRepo) -> None:
    repo = make_repo(DART, DART_CONFIGS)
    other = repo.of("packages/other/bin/run.dart", "package:other/other.dart")
    assert other.targets == ("packages/other/lib/other.dart",)


def test_dart_relative_uris_resolve_against_the_importing_file(make_repo: MakeRepo) -> None:
    repo = make_repo(DART, DART_CONFIGS)
    assert repo.of("bin/server.dart", "../lib/src/models.dart").targets == ("lib/src/models.dart",)
    missing = repo.of("bin/server.dart", "nowhere.dart")
    assert missing.status is ResolveStatus.UNRESOLVED


def test_dart_sdk_and_dependency_packages_are_external(make_repo: MakeRepo) -> None:
    repo = make_repo(DART, DART_CONFIGS)
    assert repo.of("bin/server.dart", "dart:io").status is ResolveStatus.EXTERNAL
    assert repo.of("bin/server.dart", "package:shelf/shelf.dart").status is ResolveStatus.EXTERNAL


def test_dart_package_file_missing_from_an_own_package_is_unresolved(
    make_repo: MakeRepo,
) -> None:
    repo = make_repo(DART, DART_CONFIGS)
    r = repo.of("bin/server.dart", "package:shop/src/missing.dart")
    assert r.status is ResolveStatus.UNRESOLVED


ZIG = {
    "src/main.zig": (
        'const std = @import("std");\n'
        'const httpz = @import("httpz");\n'
        'const Order = @import("models/order.zig").Order;\n'
        'const money = @import("util/money.zig");\n'
        'const Missing = @import("models/order.zig").Missing;\n'
        'const gone = @import("nowhere.zig");\n'
    ),
    "src/models/order.zig": "pub const Order = struct { id: u64 };\n",
    "src/util/money.zig": "pub fn format() void {}\n",
    "src/services/store.zig": (
        'const Order = @import("../models/order.zig").Order;\n'
        'const money = @import("../util/money.zig");\n'
    ),
}


def test_zig_member_imports_bind_the_declaration(make_repo: MakeRepo) -> None:
    repo = make_repo(ZIG)
    order = repo.of("src/main.zig", "Order")
    assert order.targets == ("src/models/order.zig",)
    assert order.symbol == "Order"
    assert not order.is_module


def test_zig_whole_file_imports_bind_the_module(make_repo: MakeRepo) -> None:
    repo = make_repo(ZIG)
    money = repo.of("src/main.zig", "util/money.zig")
    assert money.targets == ("src/util/money.zig",)
    assert money.is_module


def test_zig_paths_are_relative_to_the_importing_file(make_repo: MakeRepo) -> None:
    repo = make_repo(ZIG)
    assert repo.of("src/services/store.zig", "../util/money.zig").targets == ("src/util/money.zig",)


def test_zig_std_and_named_modules_are_external(make_repo: MakeRepo) -> None:
    repo = make_repo(ZIG)
    assert repo.of("src/main.zig", "std").status is ResolveStatus.EXTERNAL
    assert repo.of("src/main.zig", "httpz").status is ResolveStatus.EXTERNAL


def test_zig_missing_file_is_unresolved_and_missing_member_binds_the_file(
    make_repo: MakeRepo,
) -> None:
    repo = make_repo(ZIG)
    assert repo.of("src/main.zig", "nowhere.zig").status is ResolveStatus.UNRESOLVED
    assert repo.of("src/main.zig", "Missing").is_module


HASKELL = {
    "app/Main.hs": (
        "module Main (main) where\n"
        "import Shop.Routes (runServer)\n"
        "import qualified Shop.Models.Order as O\n"
        "import Shop.Models.Order (Order (..), mkOrder, orderId)\n"
        "import qualified Data.Map as Map\n"
        "import Shop.Missing\n"
        "main :: IO ()\n"
        "main = runServer 3000\n"
    ),
    "src/Shop/Routes.hs": "module Shop.Routes where\nrunServer :: Int -> IO ()\nrunServer _ = pure ()\n",
    "src/Shop/Models/Order.hs": (
        "module Shop.Models.Order where\n"
        "data Order = Order { orderId :: Int }\n"
        "mkOrder :: Int -> Order\n"
        "mkOrder = Order\n"
    ),
    "packages/extra/Vendor/Thing.hs": "module Vendor.Thing where\nthing = 1\n",
    "src/Other.hs": "module Other where\nimport Vendor.Thing\n",
}


def test_haskell_module_names_are_paths_below_a_source_directory(make_repo: MakeRepo) -> None:
    repo = make_repo(HASKELL)
    routes = repo.of("app/Main.hs", "Shop.Routes")
    assert routes.targets == ("src/Shop/Routes.hs",)
    assert routes.confidence is Confidence.HIGH
    assert routes.is_module


def test_haskell_import_lists_bind_declarations(make_repo: MakeRepo) -> None:
    repo = make_repo(HASKELL)
    order = repo.of("app/Main.hs", "Order")
    assert (order.targets, order.symbol, order.is_module) == (
        ("src/Shop/Models/Order.hs",),
        "Order",
        False,
    )
    assert repo.of("app/Main.hs", "mkOrder").symbol == "mkOrder"
    # a record field is not a top-level symbol: the module is what is in scope
    assert repo.of("app/Main.hs", "orderId").is_module


def test_haskell_aliases_keep_the_module_name(make_repo: MakeRepo) -> None:
    repo = make_repo(HASKELL)
    aliased = [i for i in repo.imports if i.importer == "app/Main.hs" and i.reference.alias == "O"]
    assert [i.targets for i in aliased] == [("src/Shop/Models/Order.hs",)]


def test_haskell_library_modules_are_external(make_repo: MakeRepo) -> None:
    repo = make_repo(HASKELL)
    assert repo.of("app/Main.hs", "Data.Map").status is ResolveStatus.EXTERNAL
    assert repo.of("app/Main.hs", "Shop.Missing").status is ResolveStatus.EXTERNAL


def test_haskell_a_path_found_only_by_its_suffix_is_medium_confidence(
    make_repo: MakeRepo,
) -> None:
    repo = make_repo(HASKELL)
    thing = repo.of("src/Other.hs", "Vendor.Thing")
    assert thing.targets == ("packages/extra/Vendor/Thing.hs",)
    assert thing.confidence is Confidence.MEDIUM


JULIA = {
    "src/Shop.jl": (
        'include("Models.jl")\n'
        'include("missing.jl")\n'
        "using .Models\n"
        "using .Store: insert!, Missing\n"
        "using ..Models: Order as O\n"
        "using Oxygen\n"
        "import JSON3\n"
    ),
    "src/Models.jl": "module Models\nstruct Order end\nend\n",
    "src/Store.jl": "module Store\nfunction insert!(x) end\nend\n",
    "web/orders.jl": "module Orders\nend\n",
    "web/app.jl": "using Orders\nusing Shared\nusing Store\n",
    "lib/Shared.jl": "module Shared\nend\n",
    "other/Shared.jl": "module Shared\nend\n",
}


def test_julia_include_is_a_file_relative_to_the_includer(make_repo: MakeRepo) -> None:
    repo = make_repo(JULIA)
    included = repo.of("src/Shop.jl", "Models.jl")
    assert included.targets == ("src/Models.jl",)
    assert included.is_module
    assert repo.of("src/Shop.jl", "missing.jl").status is ResolveStatus.UNRESOLVED


def test_julia_using_binds_the_module_in_the_file_of_that_name(make_repo: MakeRepo) -> None:
    repo = make_repo(JULIA)
    models = repo.of("src/Shop.jl", "Models")
    assert (models.targets, models.is_module) == (("src/Models.jl",), True)


def test_julia_selected_names_bind_the_declaration_or_the_module(make_repo: MakeRepo) -> None:
    repo = make_repo(JULIA)
    insert = repo.of("src/Shop.jl", "insert!")
    assert (insert.targets, insert.symbol, insert.is_module) == (
        ("src/Store.jl",),
        "insert!",
        False,
    )
    assert repo.of("src/Shop.jl", "Missing").is_module  # not declared: the module is in scope
    order = repo.of("src/Shop.jl", "Order")
    assert (order.targets, order.symbol) == (("src/Models.jl",), "Order")
    assert order.reference.alias == "O"


def test_julia_stdlib_and_dependencies_are_external(make_repo: MakeRepo) -> None:
    repo = make_repo(JULIA)
    assert repo.of("src/Shop.jl", "Oxygen").status is ResolveStatus.EXTERNAL
    assert repo.of("src/Shop.jl", "JSON3").status is ResolveStatus.EXTERNAL


def test_julia_module_files_are_found_case_insensitively_and_ambiguity_is_reported(
    make_repo: MakeRepo,
) -> None:
    repo = make_repo(JULIA)
    orders = repo.of("web/app.jl", "Orders")
    assert (orders.targets, orders.confidence) == (("web/orders.jl",), Confidence.HIGH)
    # a module defined in another directory is found by its file name, with less certainty
    store = repo.of("web/app.jl", "Store")
    assert (store.targets, store.confidence) == (("src/Store.jl",), Confidence.MEDIUM)
    shared = repo.of("web/app.jl", "Shared")
    assert shared.status is ResolveStatus.UNRESOLVED


OCAML = {
    "lib/shop.ml": (
        "open Models\n"
        "open Shop_lib.Store\n"
        "let x = Missing.f ()\n"
        "let y = List.map f []\n"
        "let w = Remote.f ()\n"
        "let v = Inner.f ()\n"
    ),
    "web/app.ml": "let z = Dup.f ()\n",
    "lib/alias.ml": "module S = Shop_lib.Store\n",
    "lib/models.ml": "type order = int\n",
    "lib/Store.ml": "let save o = o\n",
    "lib/dup.ml": "let f () = 1\n",
    "other/dup.ml": "let f () = 2\n",
    "far/remote.ml": "let f () = 3\n",
    "lib/more.ml": "module Inner = struct let f () = 4 end\n",
}


def test_ocaml_a_module_is_the_file_of_that_name_in_either_case(make_repo: MakeRepo) -> None:
    repo = make_repo(OCAML)
    models = repo.of("lib/shop.ml", "Models")
    assert (models.targets, models.is_module, models.confidence) == (
        ("lib/models.ml",),
        True,
        Confidence.HIGH,
    )
    store = repo.of("lib/shop.ml", "Store")  # the last component of Shop_lib.Store
    assert store.targets == ("lib/Store.ml",)


def test_ocaml_a_module_alias_binds_the_other_name(make_repo: MakeRepo) -> None:
    repo = make_repo(OCAML)
    alias = repo.of("lib/alias.ml", "Store")
    assert (alias.targets, alias.reference.alias) == (("lib/Store.ml",), "S")


def test_ocaml_the_standard_library_and_unknown_modules_are_external(
    make_repo: MakeRepo,
) -> None:
    repo = make_repo(OCAML)
    assert repo.of("lib/shop.ml", "List").status is ResolveStatus.EXTERNAL
    assert repo.of("lib/shop.ml", "Missing").status is ResolveStatus.EXTERNAL


def test_ocaml_ambiguity_is_reported_and_a_lone_far_file_is_medium(make_repo: MakeRepo) -> None:
    repo = make_repo(OCAML)
    assert repo.of("web/app.ml", "Dup").status is ResolveStatus.UNRESOLVED
    remote = repo.of("lib/shop.ml", "Remote")
    assert (remote.targets, remote.confidence) == (("far/remote.ml",), Confidence.MEDIUM)


def test_ocaml_a_module_declared_inside_another_file_binds_that_symbol(
    make_repo: MakeRepo,
) -> None:
    repo = make_repo(OCAML)
    inner = repo.of("lib/shop.ml", "Inner")
    assert (inner.targets, inner.symbol) == (("lib/more.ml",), "Inner")


PERL = {
    "bin/run.pl": (
        "use lib 'lib';\n"
        "use FindBin qw($Bin);\n"
        "use Shop::Order;\n"
        "use Shop::Missing;\n"
        "use POSIX qw(floor);\n"
        'require "tools/helper.pl";\n'
        "require Shop::Util;\n"
    ),
    "bin/other.pl": 'use FindBin;\nuse lib "$FindBin::Bin/../vendor/lib";\nuse Acme::Widget;\n',
    "lib/Shop/Order.pm": "package Shop::Order;\nuse parent -norequire, 'Shop::Base';\n1;\n",
    "lib/Shop/Util.pm": "package Shop::Util;\nsub f { 1 }\n1;\n",
    "bin/tools/helper.pl": "sub help { 1 }\n",
    "vendor/lib/Acme/Widget.pm": "package Acme::Widget;\n1;\n",
    "app/lib/Remote/Thing.pm": "package Remote::Thing;\n1;\n",
    "bin/far.pl": "use Remote::Thing;\n",
    "lib/Shop/Plain.pm": "package Shop::Plain;\npackage Shop::Local;\nuse parent -norequire, 'Shop::Plain';\n",
}


def test_perl_a_package_is_the_file_named_after_it_below_lib(make_repo: MakeRepo) -> None:
    repo = make_repo(PERL)
    order = repo.of("bin/run.pl", "Shop::Order")
    assert (order.targets, order.symbol, order.confidence) == (
        ("lib/Shop/Order.pm",),
        "Order",
        Confidence.HIGH,
    )
    util = repo.of("bin/run.pl", "Shop::Util")
    assert util.targets == ("lib/Shop/Util.pm",)


def test_perl_use_lib_adds_directories_to_the_search_path(make_repo: MakeRepo) -> None:
    repo = make_repo(PERL)
    # a path under $FindBin::Bin counts from the directory of the script
    widget = repo.of("bin/other.pl", "Acme::Widget")
    assert (widget.targets, widget.confidence) == (("vendor/lib/Acme/Widget.pm",), Confidence.HIGH)
    # ``use lib`` itself resolves to nothing
    assert repo.of("bin/run.pl", "lib").status is ResolveStatus.EXTERNAL


def test_perl_require_of_a_file_path_looks_beside_the_script(make_repo: MakeRepo) -> None:
    repo = make_repo(PERL)
    helper = repo.of("bin/run.pl", "tools/helper.pl")
    assert (helper.targets, helper.symbol) == (("bin/tools/helper.pl",), None)
    assert helper.is_module


def test_perl_core_and_cpan_modules_are_external_but_a_missing_project_one_is_not(
    make_repo: MakeRepo,
) -> None:
    repo = make_repo(PERL)
    assert repo.of("bin/run.pl", "POSIX").status is ResolveStatus.EXTERNAL
    assert repo.of("bin/run.pl", "FindBin").status is ResolveStatus.EXTERNAL
    assert repo.of("bin/run.pl", "Shop::Missing").status is ResolveStatus.UNRESOLVED


def test_perl_a_file_found_only_by_the_tail_of_its_path_is_medium(make_repo: MakeRepo) -> None:
    repo = make_repo(PERL)
    thing = repo.of("bin/far.pl", "Remote::Thing")
    assert (thing.targets, thing.confidence) == (("app/lib/Remote/Thing.pm",), Confidence.MEDIUM)


def test_perl_a_package_declared_in_the_importing_file_is_bound_there(
    make_repo: MakeRepo,
) -> None:
    repo = make_repo(PERL)
    plain = repo.of("lib/Shop/Plain.pm", "Shop::Plain")
    assert (plain.targets, plain.symbol) == (("lib/Shop/Plain.pm",), "Plain")
    # nothing declares ``Shop::Base``, though ``lib/Shop`` is a directory of the project
    assert repo.of("lib/Shop/Order.pm", "Shop::Base").status is ResolveStatus.UNRESOLVED
