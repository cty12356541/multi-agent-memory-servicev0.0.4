"""
Recall quality metrics for ts1 E2E (Hit@k, MRR) with optional ground-truth.

Ground truth is expressed as:
- block_id: primary mem_id returned from POST /api/v1/memory/write
- must_all_phrases: every phrase must appear in the same recalled cube's text
  (original_text + light metadata fields), OR block_id match on that cube.

Either block_id or must_all_phrases (or both) should be provided for meaningful
hit@k / MRR; otherwise rank fields are None and hits are False.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

_K_DEFAULT: Tuple[int, ...] = (1, 3, 5, 10)

_records: List[Dict[str, Any]] = []


def clear_recall_metric_records() -> None:
    _records.clear()


def append_recall_metric_record(entry: Dict[str, Any]) -> None:
    _records.append(entry)


def get_recall_metric_records() -> List[Dict[str, Any]]:
    return list(_records)


def extract_cube_text(cube: Dict[str, Any]) -> str:
    content = cube.get("content", {})
    if isinstance(content, dict):
        parts = [content.get("original_text") or ""]
        ents = content.get("entities") or []
        kws = content.get("keywords") or []
        parts.append(" ".join(str(e) for e in ents))
        parts.append(" ".join(str(k) for k in kws))
    else:
        parts = [str(content)]
    meta = cube.get("metadata") or {}
    for key in ("summary", "reason", "title"):
        v = meta.get(key)
        if v:
            parts.append(str(v))
    return "\n".join(parts)


def cube_matches_block_id(cube: Dict[str, Any], block_id: str) -> bool:
    if not block_id:
        return False
    if cube.get("mem_id") == block_id:
        return True
    meta = cube.get("metadata") or {}
    for key in ("memory_id", "mem_id", "event_id", "parent_doc_id", "id"):
        v = meta.get(key)
        if v == block_id:
            return True
        if isinstance(v, str) and block_id in v:
            return True
    return False


def cube_matches_phrases(cube: Dict[str, Any], phrases: Sequence[str]) -> bool:
    if not phrases:
        return False
    text = extract_cube_text(cube)
    return all(p in text for p in phrases)


def cube_is_relevant(
    cube: Dict[str, Any],
    block_id: Optional[str],
    must_all_phrases: Optional[Sequence[str]],
) -> bool:
    if block_id and cube_matches_block_id(cube, block_id):
        return True
    if must_all_phrases and cube_matches_phrases(cube, must_all_phrases):
        return True
    return False


def first_relevant_rank(
    memcubes: List[Dict[str, Any]],
    block_id: Optional[str],
    must_all_phrases: Optional[Sequence[str]],
) -> Optional[int]:
    if not block_id and not must_all_phrases:
        return None
    for i, c in enumerate(memcubes):
        if cube_is_relevant(c, block_id, must_all_phrases):
            return i
    return None


def compute_recall_metrics(
    scenario: str,
    *,
    query: str,
    limit: int,
    memcubes: List[Dict[str, Any]],
    block_id: Optional[str] = None,
    must_all_phrases: Optional[Sequence[str]] = None,
    stress_tag: Optional[str] = None,
) -> Dict[str, Any]:
    rank = first_relevant_rank(memcubes, block_id, must_all_phrases)
    mrr = 1.0 / (rank + 1) if rank is not None else 0.0
    # Hit@k is purely rank-based (standard IR), independent of request `limit`.
    hits = {f"hit@{k}": (rank is not None and rank < k) for k in _K_DEFAULT}
    entry: Dict[str, Any] = {
        "scenario": scenario,
        "stress_tag": stress_tag,
        "query": query,
        "limit": limit,
        "n_results": len(memcubes),
        "block_id": block_id,
        "must_all_phrases": list(must_all_phrases) if must_all_phrases else [],
        "rank0_relevant": rank,
        "mrr": round(mrr, 4),
        **{k: bool(v) for k, v in hits.items()},
    }
    return entry


def format_metric_one_line(m: Dict[str, Any]) -> str:
    r = m.get("rank0_relevant")
    rank_s = "—" if r is None else str(r)
    h1 = m.get("hit@1", False)
    h3 = m.get("hit@3", False)
    h10 = m.get("hit@10", False)
    st = m.get("stress_tag") or "-"
    return (
        f"n={m.get('n_results')} rank={rank_s} MRR={m.get('mrr')} "
        f"hit@1={h1} hit@3={h3} hit@10={h10} stress={st}"
    )


def format_recall_metrics_terminal_block() -> str:
    if not _records:
        return ""
    lines = [
        "  +------------------------------------------------------------+",
        "  |              RECALL ACCURACY (Hit@k / MRR)                 |",
        "  +------------------------------------------------------------+",
    ]
    for m in _records:
        name = str(m.get("scenario", ""))[:52]
        q = str(m.get("query", ""))[:40]
        lines.append(f"  |  {name:<52} |")
        lines.append(f"  |    q: {q:<48} |")
        lines.append(f"  |    {format_metric_one_line(m):<56} |")
    # tiny aggregates
    with_gt = [m for m in _records if m.get("rank0_relevant") is not None]
    hit10 = sum(1 for m in _records if m.get("hit@10"))
    lines.append("  +------------------------------------------------------------+")
    lines.append(
        f"  |  scenarios w/ ground truth: {len(with_gt)}/{len(_records):<24}     |"
    )
    lines.append(f"  |  hit@10 pass count:         {hit10}/{len(_records):<24}     |")
    lines.append("  +------------------------------------------------------------+")
    return "\n".join(lines)
