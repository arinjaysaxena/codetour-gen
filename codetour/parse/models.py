"""Records produced by the parser. These are the unit stored in the parse cache."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from codetour.scan.languages import Language


class SymbolKind(StrEnum):
    CLASS = "class"
    INTERFACE = "interface"
    ENUM = "enum"
    STRUCT = "struct"
    TRAIT = "trait"
    TYPE_ALIAS = "type_alias"
    FUNCTION = "function"
    METHOD = "method"


class RefKind(StrEnum):
    IMPORT = "import"
    CALL = "call"
    EXTENDS = "extends"
    IMPLEMENTS = "implements"
    INSTANTIATE = "instantiate"


class Symbol(BaseModel):
    """A definition: something another part of the code base can refer to."""

    model_config = ConfigDict(frozen=True)

    name: str
    qualified_name: str
    kind: SymbolKind
    start_line: int = Field(ge=1, description="1-based line of the definition itself")
    end_line: int = Field(ge=1)
    signature: str
    exported: bool
    parent: str | None = None
    decorators: tuple[str, ...] = ()


class Reference(BaseModel):
    """A use of a name. ``name`` is exactly what the code wrote; resolution happens later."""

    model_config = ConfigDict(frozen=True)

    kind: RefKind
    name: str
    line: int = Field(ge=1)
    enclosing: str | None = Field(
        default=None, description="qualified name of the innermost symbol containing the use"
    )
    module: str | None = Field(
        default=None, description="for imports: the module specifier as written"
    )
    alias: str | None = None
    receiver: str | None = Field(
        default=None, description="for member calls: the text of the object being called on"
    )


class FileParse(BaseModel):
    model_config = ConfigDict(frozen=True)

    path: str
    language: Language
    content_hash: str
    symbols: tuple[Symbol, ...] = ()
    references: tuple[Reference, ...] = ()
    declares: tuple[str, ...] = Field(
        default=(),
        description="namespaces and modules the file declares as a whole (F#), as written",
    )
    has_syntax_errors: bool = False
