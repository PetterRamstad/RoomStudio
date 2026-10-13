# RoomStudio phased implementation plan

> **For agentic workers:** Implement the phases as separate, independently reviewable changes. Use this plan task-by-task and record test evidence. Do not claim local GPU validation unless it ran.

**Goal:** Implement a durable, safe and testable path from room-photo ingestion through computer vision, furniture replacement, preferences and tool-controlled design orchestration.

**Architecture:** Keep the existing React/Vite frontend and FastAPI API. Add persistent metadata and file-based artifacts, isolate heavy model inference behind narrow service interfaces, and build the product workflow in dependency order. InSpatio remains optional and does not replace the SwarmUI inpainting path.

**Tech Stack:** React, TypeScript, Vite, Three.js, FastAPI, Pydantic, SQLite, Pillow, SwarmUI/SDXL, Grounding DINO, SAM/SAM2, InSpatio-World 1.5.

**Spec:** `docs/ROOMSTUDIO_IMPLEMENTATION_ROADMAP.md`

**Execution evidence:** See `docs/PHASE_IMPLEMENTATION_REPORT.md` for implemented portions, CI evidence, acceptance gaps and local GPU smoke-test requirements.

## Global constraints
- Keep model/checkpoint downloads explicit and opt-in.
- Keep datasets, source images, generated media, credentials and local env files out of Git.
- Keep the model environment separate from the FastAPI environment.
- Require a matching per-image preparation process before treating InSpatio output as meaningful.
- CI must not require local GPU models or private datasets.
- Preserve manual furniture masking as fallback.
- Do not expose local GPU endpoints publicly without authentication and hardening.
- Implement scoped tool permissions and explicit approval for consequential agent actions.

## Review Focus
1. Does API restart preserve records and artifacts? Test with a temporary SQLite database and output root.
2. Can malformed/oversized or mismatched image inputs safely fail? Test route validation and actual image decoding.
3. Are per-image depth/camera metadata and output paths correctly associated? Test mocked preparation, runner outputs and collision isolation.
4. Does any vision model become a hard dependency at app startup? Test missing-model behavior and mocked service paths.
5. Can an agent or frontend input trigger unauthorized arbitrary path access, public requests, repeated jobs, or destructive state changes? Test path boundaries, auth gates, idempotency and tool permissions.

---

## Task 0: Baseline checks and governance record

**Files:** `docs/ROOMSTUDIO_IMPLEMENTATION_ROADMAP.md`, `docs/ROOMSTUDIO_IMPLEMENTATION_PLAN.md`, existing CI.

- [ ] Record the branch commit and relevant environment setup.
- [ ] Run frontend build, backend tests, and current CI.
- [ ] Record failures as baseline findings instead of silently fixing unrelated issues.
- [ ] Add a phase report template with assumptions, uncertainty, test results and next action.

**Acceptance:** Baseline results are documented and can be reproduced.

## Task 1: Room and artifact persistence

**Files (proposed):** `backend/services/storage.py`, `backend/services/room_repository.py`, `backend/models/room.py`, `tests/test_storage.py`, API routes.

- [ ] Define Room, Asset, ProcessingJob and DesignVersion tables with migrations/versioning.
- [ ] Implement a configured local artifact store that resolves paths under one trusted root.
- [ ] Add image ingestion with MIME allowlist, actual image decoding, EXIF orientation and upload cap.
- [ ] Return opaque IDs, not arbitrary paths.
- [ ] Add restart/persistence, validation, path traversal and cleanup tests.

**Acceptance:** Metadata and artifacts persist after API restart; originals remain immutable; unsafe inputs fail.

## Task 2: DINO/SAM vision service

**Files (proposed):** `backend/services/vision.py`, `backend/services/vision_models.py`, `tests/test_vision.py`, model setup docs.

- [ ] Inventory existing local config/checkpoint paths and record model versions/license.
- [ ] Define typed detection and mask contracts.
- [ ] Implement readiness checks distinct from inference smoke tests.
- [ ] Add detection/segmentation adapters behind lazy-loaded interfaces.
- [ ] Add human mask confirmation and manual-mask fallback in UI.
- [ ] Test missing weights, no detections, low confidence, multiple objects and shape mismatch.

**Acceptance:** The UI can review model-suggested masks, but a model failure never disables manual masking.

## Task 3: InSpatio input preparation and viewer correctness

**Files (proposed):** `backend/services/inspatio_prepare.py`, `backend/services/inspatio_worker.py`, `tests/test_inspatio_prepare.py`, frontend spatial panel.

- [ ] Confirm the official preparation/depth interface against the installed upstream commit.
- [ ] Generate per-image scene/depth/camera data rather than borrowing metadata.
- [ ] Validate prepared scene schema before enqueue.
- [ ] Enforce job-specific output isolation and documented result discovery.
- [ ] Keep trajectory labels honest until camera-matrix generation is implemented.
- [ ] Add tests with fake runner outputs and temporary scene templates.
- [ ] Execute official example and one room-photo local smoke tests.

**Acceptance:** The adapter only sends validated, image-matched scenes and returns a job-specific result. Real inference remains gated on local validation.

## Task 4: Furniture catalog and controlled replacement

Catalog CSV import is available through `scripts/import_furniture_catalog.py`. See `docs/FURNITURE_CATALOG.md` for required columns, dry-run behavior, and provenance rules.

**Files (proposed):** `backend/models/catalog.py`, `backend/services/catalog.py`, `backend/services/replacement.py`, `tests/test_catalog.py`, UI product selector.

- [ ] Define products and sourced metadata/attribution; do not invent dimensions.
- [ ] Add a small curated catalog first.
- [ ] Tie product, selected object, mask and design version together.
- [ ] Preserve original image and create an immutable new version per attempt.
- [ ] Keep SwarmUI inpainting independent from InSpatio.
- [ ] Add undo and before/after comparison.
- [ ] Define a small evaluation protocol for target quality and unmasked changes.

**Acceptance:** User can select one item, pick one product, approve mask, generate and compare versions with provenance.

## Task 5: Multi-round recommender

**Files (proposed):** `backend/services/preferences.py`, `backend/services/recommender.py`, `backend/models/preferences.py`, `tests/test_recommender.py`, preference UI.

- [ ] Define a versioned preference vector and explicit preference dimensions.
- [ ] Record pairwise choices and rejected alternatives with consent.
- [ ] Update the profile deterministically from feedback; keep editable/resettable.
- [ ] Rank catalog candidates with hard constraint filtering and soft preference scores.
- [ ] Preserve variety and explain recommendations.
- [ ] Test cold start, ties, no candidates, hard-constraint failure and reset.

**Acceptance:** Repeated preference rounds visibly change ranking; profile is transparent, resettable and persisted.

## Task 6: Bounded design-agent workflow

**Files (proposed):** `backend/agents/orchestrator.py`, `backend/agents/tools.py`, `backend/agents/policy.py`, `tests/test_agent_policy.py`, workflow UI/logs.

- [ ] Start with deterministic orchestration; do not enable unrestricted shell/filesystem tools.
- [ ] Register only narrow typed tools for room state, masks, catalog search/ranking, preview, replacement and optional spatial video.
- [ ] Add explicit permission decisions and approval gates for costly or consequential actions.
- [ ] Log each call and result with an idempotency key and bounded retries.
- [ ] Add critique and independent verification checkpoints.
- [ ] Test prompt injection, invalid tool args, retry exhaustion and denied permissions.

**Acceptance:** Agent completes an approved workflow via registered tools with traceability, predictable termination and human control.

## Task 7: Integration, DevOps and release readiness

**Files (proposed):** frontend workflow components, API contracts, `.github/workflows/ci.yml`, docs and smoke-test scripts.

- [ ] Connect the end-to-end UI flow from image upload to replacement and optional spatial preview.
- [ ] Add status views for each independent backend dependency.
- [ ] Add authentication, request-size/rate limits and remote-access hardening before non-local use.
- [ ] Expand CI for types, tests, API/schema validation and mocked worker tests.
- [ ] Provide opt-in scripts for local GPU smoke tests.
- [ ] Add operational docs: setup, licenses, logs, retention, failure recovery, limitations.
- [ ] Run the final checklist on several room images; record gaps.

**Acceptance:** deterministic CI passes, model smoke tests are reproducible, and remote access is guarded.

## Definition of done per task
- Tests are written or updated and run.
- Existing behavior remains intact outside the approved scope.
- Diff is reviewed for scope, secrets, generated artifacts and unsafe paths.
- Creator submits structured handoff; Critic review is recorded; Verifier reports PASS, PASS_WITH_LIMITATIONS, FAIL or INCONCLUSIVE.
- Unresolved failures and unverified GPU behavior are explicitly documented.

## Required local validation commands

```bash
npm install
npm run build
python -m pip install -r backend/requirements.txt
python -m pytest -q
```

Run InSpatio, DINO/SAM and SwarmUI smoke tests only after their local environments and model assets are confirmed. These commands are recommendations, not tests claimed to have run during planning.