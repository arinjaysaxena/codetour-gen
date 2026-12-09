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
