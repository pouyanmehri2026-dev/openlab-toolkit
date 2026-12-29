"""Persian PDF extraction and text-quality utilities."""
from .text import Options, normalize, audit, Audit, TextResult
from .document import extract_pdf, Document, Page, ExtractionError
from .evaluate import compare
__all__ = ["Options", "normalize", "audit", "Audit", "TextResult",
           "extract_pdf", "Document", "Page", "ExtractionError", "compare"]
__version__ = "0.1.0"
