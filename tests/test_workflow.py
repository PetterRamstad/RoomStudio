import pytest

from backend.services.room_store import RoomStore
from backend.services.workflow import DesignWorkflowService


def test_workflow_is_created_pending_approval_and_logs_plan(tmp_path):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")
    room = store.create_room_record(room_type="Living room")
    store.add_product({
        "id": "sofa-1", "name": "Beige sofa", "category": "sofa",
        "styleTags": ["Scandinavian"], "colorMaterial": ["beige"],
        "source": "Manual catalog", "dimensionsVerified": False,
    })
    workflows = DesignWorkflowService(store)

    created = workflows.create_replacement_plan(
        room_id=room["id"], target_furniture="sofa", product_id="sofa-1",
        prompt="Replace the selected sofa, preserve the room.",
    )

    assert created["status"] == "awaiting_approval"
    assert created["approvalRequired"] is True
    assert created["events"][0]["tool"] == "get_room_state"
    assert any(event["tool"] == "critic_review" for event in created["events"])
    assert any(event["tool"] == "verify_replacement_inputs" and event["status"] == "blocked"
               for event in created["events"])
    assert created["events"][-1]["tool"] == "request_user_approval"


def test_workflow_cannot_approve_unknown_or_unplanned_tool(tmp_path):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")
    workflows = DesignWorkflowService(store)

    with pytest.raises(KeyError):
        workflows.approve("missing-run")


def test_workflow_approval_changes_status_without_running_gpu_calls(tmp_path):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")
    room = store.create_room_record(room_type="Living room")
    store.add_product({
        "id": "sofa-1", "name": "Beige sofa", "category": "sofa",
        "styleTags": ["Scandinavian"], "colorMaterial": ["beige"],
        "source": "Manual catalog", "dimensionsVerified": False,
    })
    workflows = DesignWorkflowService(store)
    run = workflows.create_replacement_plan(room["id"], "sofa", "sofa-1", "Replace sofa")

    approved = workflows.approve(run["id"])

    assert approved["status"] == "approved"
    assert approved["approvalRequired"] is True
    assert "generationStarted" not in approved


def test_approved_agent_run_can_be_claimed_for_execution_only_once(tmp_path):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")
    room = store.create_room_record(room_type="Living room")
    store.add_product({
        "id": "sofa-claim", "name": "Beige sofa", "category": "sofa",
        "styleTags": ["Scandinavian"], "colorMaterial": ["beige"],
        "source": "Manual catalog", "dimensionsVerified": False,
    })
    workflows = DesignWorkflowService(store)
    run = workflows.create_replacement_plan(room["id"], "sofa", "sofa-claim", "Replace sofa")
    workflows.approve(run["id"])
    first = store.claim_agent_run_for_execution(run["id"], [{"tool": "run_inpainting", "status": "running"}])
    second = store.claim_agent_run_for_execution(run["id"], [{"tool": "run_inpainting", "status": "running"}])

    assert first is not None
    assert first["status"] == "executing"
    assert second is None
