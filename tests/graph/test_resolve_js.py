from __future__ import annotations

from codetour.graph import Confidence, ResolveStatus
from codetour.graph.repo_index import strip_jsonc

from .conftest import MakeRepo

FILES = {
    "src/server.ts": (
        "import express from 'express';\n"
        "import { ordersRouter } from './routes/orders';\n"
        "import { Order } from './models.js';\n"
        "import * as util from './util';\n"
        "import { thing } from './barrel';\n"
        "import { gone } from './missing';\n"
        "import { notThere } from './models';\n"
        "import def from './util';\n"
    ),
    "src/routes/orders.ts": "export function ordersRouter() {}\n",
    "src/models.ts": "export interface Order { id: string }\n",
    "src/util/index.ts": "export const x = 1;\n",
    "src/barrel/index.ts": "export * from './deep';\nexport { renamed } from './other';\n",
    "src/barrel/deep.ts": "export function thing() {}\n",
    "src/barrel/other.ts": "export function renamed() {}\n",
}


def test_relative_named_import_binds_symbol(make_repo: MakeRepo) -> None:
    repo = make_repo(FILES)
    r = repo.of("src/server.ts", "ordersRouter")
    assert (r.status, r.confidence, r.targets, r.symbol) == (
        ResolveStatus.RESOLVED,
        Confidence.HIGH,
        ("src/routes/orders.ts",),
        "ordersRouter",
    )


def test_js_extension_maps_to_ts_source_and_directories_to_index(make_repo: MakeRepo) -> None:
    repo = make_repo(FILES)
    assert repo.of("src/server.ts", "Order", "./models.js").targets == ("src/models.ts",)
    assert repo.of("src/server.ts", "*", "./util").targets == ("src/util/index.ts",)
    assert repo.of("src/server.ts", "default", "./util").symbol is None


def test_barrel_re_exports_are_followed(make_repo: MakeRepo) -> None:
    repo = make_repo(FILES)
    r = repo.of("src/server.ts", "thing")
    assert r.targets == ("src/barrel/deep.ts",)
    assert r.symbol == "thing"
    assert r.confidence is Confidence.MEDIUM


def test_external_missing_and_undefined_names(make_repo: MakeRepo) -> None:
    repo = make_repo(FILES)
    assert repo.of("src/server.ts", "default", "express").status is ResolveStatus.EXTERNAL
    assert repo.of("src/server.ts", "gone").status is ResolveStatus.UNRESOLVED
    undefined = repo.of("src/server.ts", "notThere")
    assert undefined.confidence is Confidence.MEDIUM
    assert undefined.targets == ("src/models.ts",)


TSCONFIG = """
{
  // comments and trailing commas are legal in tsconfig
  "compilerOptions": {
    "baseUrl": ".",
    "paths": { "@/*": ["src/*"], "@lib": ["src/lib/index.ts"], },
  },
}
"""


def test_tsconfig_paths_and_base_url(make_repo: MakeRepo) -> None:
    repo = make_repo(
        {
            "src/app.ts": (
                "import { a } from '@/features/a';\n"
                "import { l } from '@lib';\n"
                "import { b } from 'src/features/b';\n"
                "import { nope } from '@/features/nope';\n"
                "import react from 'react';\n"
            ),
            "src/features/a.ts": "export const a = 1;\n",
            "src/features/b.ts": "export const b = 1;\n",
            "src/lib/index.ts": "export const l = 1;\n",
        },
        {"tsconfig.json": TSCONFIG},
    )
    assert repo.of("src/app.ts", "a").targets == ("src/features/a.ts",)
    assert repo.of("src/app.ts", "l").targets == ("src/lib/index.ts",)
    assert repo.of("src/app.ts", "b").targets == ("src/features/b.ts",)
    assert repo.of("src/app.ts", "nope").status is ResolveStatus.UNRESOLVED
    assert repo.of("src/app.ts", "default").status is ResolveStatus.EXTERNAL


def test_nested_tsconfig_wins_over_the_root_one(make_repo: MakeRepo) -> None:
    repo = make_repo(
        {
            "packages/web/src/main.ts": "import { v } from '~/v';\n",
            "packages/web/src/v.ts": "export const v = 1;\n",
        },
        {"packages/web/tsconfig.json": '{"compilerOptions": {"paths": {"~/*": ["src/*"]}}}'},
    )
    assert repo.of("packages/web/src/main.ts", "v").targets == ("packages/web/src/v.ts",)


def test_strip_jsonc_keeps_urls_inside_strings() -> None:
    text = '{"a": "http://x/*y*/", /* c */ "b": [1,2,],}'
    import json

    assert json.loads(strip_jsonc(text)) == {"a": "http://x/*y*/", "b": [1, 2]}
