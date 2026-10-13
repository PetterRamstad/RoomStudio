from __future__ import annotations

from collections import Counter
from typing import Any

from backend.services.room_store import RoomStore


class PreferenceRecommender:
    """Transparent content-based preference profile and catalog ranker.

    The first version learns from explicit product choices only. It does not
    train a model on the user's image dataset and keeps a readable vector.
    """

    def __init__(self, store: RoomStore):
        self.store = store

    def record_choice(
        self, profile_id: str, shown_product_ids: list[str], chosen_product_id: str,
        feedback_type: str = "choose",
    ) -> dict[str, Any]:
        profile_id = profile_id.strip()
        if not profile_id or len(profile_id) > 120:
            raise ValueError("profileId must contain 1 to 120 characters.")
        if feedback_type not in {"choose", "like", "dislike", "not_interested"}:
            raise ValueError("feedbackType must be choose, like, dislike, or not_interested.")
        self.store.record_feedback(profile_id, shown_product_ids, chosen_product_id, feedback_type)
        vector: dict[str, Counter[str]] = {
            "styles": Counter(), "materials": Counter(), "categories": Counter()
        }
        feedback = self.store.get_feedback(profile_id)
        for event in feedback:
            chosen = self.store.get_product(event["chosenProductId"])
            if not chosen:
                continue
            weight = -1 if event.get("feedbackType") in {"dislike", "not_interested"} else 1
            for tag in chosen.get("styleTags", []):
                vector["styles"][str(tag)] += weight
            for tag in chosen.get("colorMaterial", []):
                vector["materials"][str(tag)] += weight
            vector["categories"][str(chosen["category"])] += weight
        current = self.store.get_preferences(profile_id)
        profile_version = (current or {}).get("version", 0) + 1
        serialized = {
            key: dict(sorted((tag, count) for tag, count in counter.items() if count != 0))
            for key, counter in vector.items()
        }
        return self.store.save_preferences(profile_id, serialized, profile_version)

    def get_profile(self, profile_id: str) -> dict[str, Any]:
        return self.store.get_preferences(profile_id) or {
            "profileId": profile_id, "vector": {"styles": {}, "materials": {}, "categories": {}},
            "version": 0, "updatedAt": None,
        }

    def reset(self, profile_id: str) -> dict[str, Any]:
        # Feedback remains as an audit history; resetting the active vector
        # intentionally does not silently erase the choice history.
        current = self.store.get_preferences(profile_id)
        version = (current or {}).get("version", 0) + 1
        self.store.deactivate_feedback(profile_id)
        return self.store.save_preferences(
            profile_id, {"styles": {}, "materials": {}, "categories": {}}, version
        )

    @staticmethod
    def _feature_set(product: dict[str, Any]) -> set[str]:
        features = {
            "style:" + str(tag).strip().casefold()
            for tag in product.get("styleTags", []) if str(tag).strip()
        }
        features.update(
            "material:" + str(tag).strip().casefold()
            for tag in product.get("colorMaterial", []) if str(tag).strip()
        )
        return features

    @classmethod
    def _near_duplicate(cls, left: dict[str, Any], right: dict[str, Any]) -> bool:
        """Detect same-category products with highly overlapping descriptive metadata."""
        if str(left.get("category", "")).casefold() != str(right.get("category", "")).casefold():
            return False
        left_features = cls._feature_set(left)
        right_features = cls._feature_set(right)
        if not left_features or not right_features:
            # Sparse catalog rows should not all be treated as duplicates.
            left_name = " ".join(str(left.get("name", "")).casefold().split())
            right_name = " ".join(str(right.get("name", "")).casefold().split())
            return bool(left_name and left_name == right_name)
        overlap = len(left_features & right_features) / len(left_features | right_features)
        return overlap >= 0.65

    @classmethod
    def diversify_round(
        cls, ranked_products: list[dict[str, Any]], round_size: int = 5
    ) -> list[dict[str, Any]]:
        """Promote metadata diversity in the visible top round while retaining every candidate.

        The highest-ranked product remains first. The algorithm then chooses the highest-ranked
        candidate that is not near-duplicate to an item already selected. If all remaining
        candidates are similar, it falls back to the highest-ranked remaining item. Remaining
        catalog products retain their relevance order after the visible round.
        """
        if round_size <= 1 or len(ranked_products) <= 2:
            return list(ranked_products)

        remaining = list(ranked_products)
        selected: list[dict[str, Any]] = []
        target_size = min(round_size, len(remaining))
        while remaining and len(selected) < target_size:
            chosen_index = next(
                (
                    index for index, candidate in enumerate(remaining)
                    if all(not cls._near_duplicate(candidate, prior) for prior in selected)
                ),
                0,
            )
            selected.append(remaining.pop(chosen_index))
        return selected + remaining

    def rank(self, profile_id: str, products: list[dict[str, Any]] | None = None,
             category: str | None = None, max_price: float | None = None,
             max_width_mm: float | None = None, max_depth_mm: float | None = None) -> list[dict[str, Any]]:
        candidates = list(products if products is not None else self.store.list_products())
        candidates = [item for item in candidates if item.get("enabled", True)]
        if category:
            candidates = [item for item in candidates if item.get("category", "").lower() == category.lower()]
        if max_price is not None:
            candidates = [item for item in candidates if item.get("price") is not None and item["price"] <= max_price]
        if max_width_mm is not None:
            candidates = [item for item in candidates if item.get("dimensions", {}).get("widthMm") is not None
                          and item["dimensions"]["widthMm"] <= max_width_mm]
        if max_depth_mm is not None:
            candidates = [item for item in candidates if item.get("dimensions", {}).get("depthMm") is not None
                          and item["dimensions"]["depthMm"] <= max_depth_mm]

        profile = self.get_profile(profile_id)["vector"]
        styles = profile.get("styles", {})
        materials = profile.get("materials", {})
        categories = profile.get("categories", {})
        ranked = []
        for product in candidates:
            reasons: list[str] = []
            score = 0.0
            for tag in product.get("styleTags", []):
                weight = float(styles.get(str(tag), 0))
                score += weight * 2.0
                if weight > 0:
                    reasons.append(f"Matches preferred style: {tag}")
            for tag in product.get("colorMaterial", []):
                weight = float(materials.get(str(tag), 0))
                score += weight
                if weight > 0:
                    reasons.append(f"Matches preferred material/color: {tag}")
            score += float(categories.get(str(product.get("category", "")), 0)) * 0.25
            ranked.append({**product, "score": round(score, 4), "matchReasons": reasons})
        ranked.sort(key=lambda item: (-item["score"], item["name"].casefold(), item["id"]))
        return ranked
