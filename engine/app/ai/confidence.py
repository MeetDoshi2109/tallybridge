"""
Confidence scoring utilities.
Combines classifier score + mapping history to produce a final confidence.
"""


def combine_confidence(classifier_score: int, mapping_score: int, history_count: int) -> int:
    """
    Weighted blend:
    - If a historical mapping exists (history_count > 0), weight it heavily.
    - Otherwise rely on classifier + mapping fuzzy score.
    """
    if history_count >= 5:
        # Well-established mapping from many approvals
        return min(100, mapping_score + 5)
    if history_count >= 1:
        return max(classifier_score, mapping_score)
    # No history — use classifier only
    return classifier_score


def classify_confidence(score: int) -> str:
    """Returns human-readable tier label per spec thresholds."""
    if score >= 95:
        return "STRONG"
    if score >= 75:
        return "SUGGEST"
    if score > 0:
        return "MANUAL"
    return "UNMAPPED"
