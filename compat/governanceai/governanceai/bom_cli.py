"""Deprecated compatibility shim for ``governanceai.bom_cli``. Use ``argorix.bom_cli``."""

from argorix.bom_cli import build_parser, main  # noqa: F401

__all__ = ["build_parser", "main"]
