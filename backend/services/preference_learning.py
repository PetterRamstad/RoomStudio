"""Deterministic preference-learning primitives adapted for RoomStudio.

This module is intentionally independent of a database and LLM provider. It
can be unit-tested locally and called by RoomStudio's existing recommender.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
from math import sqrt
from typing import Any, Iterable


RATING_WEIGHTS = {1: -1.0, 2: -0.5, 3: 0.0, 4: 0.5, 5: 1.0}


def rating_weight(rating: int) -> float:
    try:
        return RATING_WEIGHTS[int(rating)]
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("rating must be an integer from 1 to 5") from exc


def build_preference_profile(
    feedback: Iterable[dict[str, Any]],
) -> dict[str, float]:
    """Aggregate normalized style/material/category signals from user feedback."""
    scores: defaultdict[str, float] = defaultdict(float)
    for item in feedback:
        weight = rating_weight(item.get("rating", 3))
        signal = str(item.get("feedbackType", "")).lower()
        if signal == "like":
            weight += 0.25
        elif signal in {"dislike", "not_interested"}:
            weight -= 0.25
        attributes = item.get("attributes") or []
        for attribute in attributes:
            key = str(attribute).strip().lower()
            if key:
                scores[key] += weight
    return dict(sorted(scores.items()))


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if len(left) != len(right):
        raise ValueError("vectors must have equal dimensions")
    left_norm = sqrt(sum(value * value for value in left))
    right_norm = sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return sum(a * b for a, b in zip(left, right, strict=True)) / (left_norm * right_norm)


@dataclass(frozen=True)
class RankedRecommendation:
    item: dict[str, Any]
    score: float
    reasons: tuple[str, ...]


def rank_recommendations(
    candidates: Iterable[dict[str, Any]],
    profile: dict[str, float],
    *,
    retrieval_scores: dict[str, float] | None = None,
    retrieval_weight: float = 0.35,
) -> list[RankedRecommendation]:
    """Rank candidates using existing metadata plus optional visual similarity."""
    if not 0.0 <= retrieval_weight <= 1.0:
        raise ValueError("retrieval_weight must be between 0 and 1")
    retrieval_scores = retrieval_scores or {}
    ranked = []
    for item in candidates:
        item_id = str(item.get("id", ""))
        attributes = {
            str(value).strip().lower()
            for value in (item.get("styleTags") or []) + (item.get("colorMaterial") or [])
        }
        signals = [profile[value] for value in attributes if value in profile]
        preference_score = sum(signals) / len(signals) if signals else 0.0
        visual_score = max(0.0, min(1.0, float(retrieval_scores.get(item_id, 0.0))))
        normalized_preference = 0.5 + 0.5 * (preference_score / (1.0 + abs(preference_score)))
        score = (
            (1.0 - retrieval_weight) * normalized_preference
            + retrieval_weight * visual_score
        )
        reasons = []
        if signals:
            reasons.append("matches recorded style or material preferences")
        if visual_score > 0:
            reasons.append("visually similar to previously selected items")
        ranked.append(RankedRecommendation(item, score, tuple(reasons)))
    return sorted(ranked, key=lambda result: (-result.score, str(result.item.get("id", ""))))


def select_diverse(
    ranked: Iterable[RankedRecommendation], count: int
) -> list[RankedRecommendation]:
    """Prefer category/style variety, then fill remaining slots by score."""
    if count < 0:
        raise ValueError("count cannot be negative")
    values = list(ranked)
    selected = []
    seen = set()
    for candidate in values:
        item = candidate.item
        group = (
            str(item.get("category", "unknown")).lower(),
            str((item.get("styleTags") or ["unknown"])[0]).lower(),
        )
        if group not in seen:
            selected.append(candidate)
            seen.add(group)
        if len(selected) >= count:
            return selected[:count]
    chosen_ids = {str(item.item.get("id", "")) for item in selected}
    for candidate in values:
        if str(candidate.item.get("id", "")) not in chosen_ids:
            selected.append(candidate)
        if len(selected) >= count:
            break
    return selected[:count]


def stable_exploration_value(user_id: str, round_number: int, item_id: str) -> float:
    """Stable deterministic tie-break signal, useful for reproducible experiments."""
    raw = f"{user_id}:{round_number}:{item_id}".encode("utf-8")
    return int.from_bytes(sha256(raw).digest()[:8], "big") / 2**64


def exploration_bonus(observation_count: int) -> float:
    """Uncertainty bonus decreases as more feedback is collected."""
    if observation_count < 0:
        raise ValueError("observation_count cannot be negative")
    return 1.0 / (1.0 + observation_count)


def summarize_attribute_counts(items: Iterable[dict[str, Any]]) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for item in items:
        for value in item.get("styleTags") or []:
            counts[str(value).strip().lower()] += 1
    return dict(sorted(counts.items()))
