"""Reproducible, bounded character/word error rates against a human reference."""
from __future__ import annotations
from .text import Options, normalize

def _distance(a, b, max_cells: int) -> int:
    if len(a)*len(b)>max_cells:
        raise ValueError("Comparison exceeds computation limit; compare shorter chunks")
    if len(a)<len(b): a,b=b,a
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        curr=[i]
        for j,y in enumerate(b,1):
            curr.append(min(curr[-1]+1,prev[j]+1,prev[j-1]+(x!=y)))
        prev=curr
    return prev[-1]

def compare(reference: str, candidate: str, *, normalize_first: bool = False,
            max_cells: int = 4_000_000) -> dict:
    """Exact edit distance; CER/WER may exceed 1 for insertions. Empty ref → null."""
    if max_cells<1: raise ValueError("max_cells must be positive")
    if normalize_first:
        reference=normalize(reference,Options()).text
        candidate=normalize(candidate,Options()).text
    rd,cd=reference.split(),candidate.split()
    c=_distance(reference,candidate,max_cells)
    w=_distance(rd,cd,max_cells)
    return {"character_edits":c,"reference_characters":len(reference),
            "character_error_rate":c/len(reference) if reference else None,
            "word_edits":w,"reference_words":len(rd),
            "word_error_rate":w/len(rd) if rd else None,"normalized":normalize_first}
