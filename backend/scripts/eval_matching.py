"""Evaluate matching precision and recall across the 30-item seed dataset.

Usage:
  cd backend
  .\\.venv\\Scripts\\python.exe -m scripts.eval_matching
"""

from dataclasses import asdict
import re

from scripts.seed_data import SEED_ITEMS, SeedItem
from app.matching_config import MATCH_THRESHOLD, POSSIBLE_THRESHOLD
from app.services.scoring import (
    classify_score,
    compute_weighted_score,
    is_time_compatible,
    score_attributes,
    score_distance,
    score_time,
)


def _jaccard_text_similarity(a: SeedItem, b: SeedItem) -> float:
    """Deterministic lexical proxy for 768-d text embedding similarity in offline eval."""
    text_a = f"{a.category} {a.title} {a.colour} {a.brand} {a.description} {a.place_name}".lower()
    text_b = f"{b.category} {b.title} {b.colour} {b.brand} {b.description} {b.place_name}".lower()
    tokens_a = set(re.findall(r"[a-z0-9]+", text_a))
    tokens_b = set(re.findall(r"[a-z0-9]+", text_b))
    if not tokens_a or not tokens_b:
        return 0.0
    return len(tokens_a & tokens_b) / len(tokens_a | tokens_b)


def evaluate() -> dict[str, float]:
    lost_items = [item for item in SEED_ITEMS if item.kind == "lost"]
    found_items = [item for item in SEED_ITEMS if item.kind == "found"]

    tp = fp = fn = tn = 0

    for lost in lost_items:
        for found in found_items:
            is_true_pair = lost.pair_key == found.key
            if not is_time_compatible(lost.occurred_from, found.occurred_from):
                predicted_match = False
            else:
                lost_dict = asdict(lost)
                found_dict = asdict(found)
                text_sim = _jaccard_text_similarity(lost, found)
                breakdown = compute_weighted_score(
                    image_sim=None,
                    text_sim=text_sim,
                    attr_score=score_attributes(lost_dict, found_dict),
                    dist_score=score_distance(lost_dict, found_dict),
                    time_score=score_time(lost.occurred_from, lost.occurred_to, found.occurred_from),
                )
                tier = classify_score(breakdown.heuristic_score)
                predicted_match = tier in ("match", "possible")

            if predicted_match and is_true_pair:
                tp += 1
            elif predicted_match and not is_true_pair:
                fp += 1
            elif not predicted_match and is_true_pair:
                fn += 1
            else:
                tn += 1

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0

    print(f"Evaluated {len(lost_items)} lost x {len(found_items)} found = {len(lost_items) * len(found_items)} pairs")
    print(f"Thresholds: match >= {MATCH_THRESHOLD:.2f}, possible >= {POSSIBLE_THRESHOLD:.2f}")
    print(f"TP={tp}  FP={fp}  FN={fn}  TN={tn}")
    print(f"Precision: {precision:.3f}")
    print(f"Recall:    {recall:.3f}")
    print(f"F1:        {f1:.3f}")
    return {"precision": precision, "recall": recall, "f1": f1, "tp": tp, "fp": fp, "fn": fn}


if __name__ == "__main__":
    evaluate()
