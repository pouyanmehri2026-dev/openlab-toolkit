"""Offline Unicode diagnostics; no source files are modified."""
from .scanner import Finding, scan_text

__version__ = "0.1.0"
__all__ = ["Finding", "scan_text", "__version__"]
