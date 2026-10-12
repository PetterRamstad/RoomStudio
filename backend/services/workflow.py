from __future__ import annotations

from typing import Any

from backend.services.room_store import RoomStore


REGISTERED_TOOLS = {
    "get_room_state",
    "get_user_preferences",
    "rank_products",
    "preview_replacement",
    "run_inpainting",
    "request_user_approval",
}


class DesignWorkflowService:
    """Bounded workflow planner. Planning and approval never launch inference."""

    def __init__(self, store: RoomStore):
        self.store = store

    def create_replacement_plan(self, room_id: str, target_furniture: str,
                                product_id: str, prompt: str,
                                mask_asset_id: str | None = None) -> dict[str, Any]:
        if self.store.get_room(room_id) is None:
            raise KeyError("Room was not found.")
        product = self.store.get_product(product_id)
        if product is None or not product.get("enabled", True):
            raise KeyError("Active catalog product was not found.")
        if not target_furniture.strip() or not prompt.strip():
            raise ValueError("targetFurniture and prompt are required.")
        mask_asset = None
        if mask_asset_id:
            mask_asset = next(
                (asset for asset in room.get("assets", [])
                 if asset["id"] == mask_asset_id and asset["kind"] == "segmentation-mask"),
                None,
            )
            if mask_asset is None:
                raise ValueError("maskAssetId must refer to a segmentation mask owned by this room.")
        events = [
            {"tool": "get_room_state", "status": "completed", "evidence": {"roomId": room_id}},
            {"tool": "get_user_preferences", "status": "planned", "evidence": {"profileId": "local"}},
            {"tool": "rank_products", "status": "completed",
             "evidence": {"selectedProductId": product_id, "productName": product["name"]}},
            {"tool": "preview_replacement", "status": "planned" if mask_asset else "blocked",
             "evidence": {"targetFurniture": target_furniture, "productId": product_id,
                          "maskAssetId": mask_asset_id,
                          "reason": None if mask_asset else "Run detection/segmentation and select a reviewed mask before execution."}},
            {"tool": "request_user_approval", "status": "pending",
             "evidence": {"message": "Approve this plan before any expensive generation is started."}},
        ]
        # Assert the plan contains only registered tools, not arbitrary executable actions.
        if any(event["tool"] not in REGISTERED_TOOLS for event in events):
            raise RuntimeError("Workflow contains an unregistered tool.")
        return self.store.create_agent_run(
            room_id=room_id,
            request={"targetFurniture": target_furniture, "productId": product_id, "prompt": prompt,
                     "maskAssetId": mask_asset_id},
            events=events,
            status="awaiting_approval",
            approval_required=True,
            approved=False,
        )

    def approve(self, run_id: str) -> dict[str, Any]:
        run = self.store.get_agent_run(run_id)
        if run is None:
            raise KeyError("Agent workflow was not found.")
        if run["status"] == "approved" and run["approved"]:
            return run
        if run["status"] != "awaiting_approval":
            raise ValueError("Only workflows awaiting approval can be approved.")
        events = list(run["events"])
        for event in reversed(events):
            if event.get("tool") == "request_user_approval":
                event["status"] = "approved"
                break
        # Approval only authorizes the plan. A subsequent explicit action starts
        # generation; no GPU job is launched by this endpoint.
        return self.store.update_agent_run(run_id, status="approved", approved=True, events=events)
