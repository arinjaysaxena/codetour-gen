"""codetour: guided tours of a code repository, built from static analysis."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("codetour-gen")
except PackageNotFoundError:  # running from a source tree that is not installed
    __version__ = "0.0.0"

__all__ = ["__version__"]
