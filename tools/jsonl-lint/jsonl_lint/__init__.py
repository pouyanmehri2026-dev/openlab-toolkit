"""Bounded streaming JSON Lines validation and explicit repair."""
from .core import lint, repair, load_schema

__all__ = ["lint", "repair", "load_schema"]
__version__ = "0.1.0"
