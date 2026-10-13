# Phases 0–7 implementation report

**Date:** 2026-10-12  
**Repository:** `PetterRamstad/RoomStudio`  
**Implementation branch:** `feat/roomstudio-phases-0-7`  
**Scope:** Best-effort implementation of the RoomStudio roadmap, preserving the existing React/Vite, FastAPI, SwarmUI/SDXL and isolated InSpatio architecture.

**Latest code verification:** GitHub Actions run [38257978722](https://github.com/PetterRamstad/RoomStudio/actions/runs/38257978722) on commit `9753fa907d9017c090621258ccba23a409f021e6` completed successfully: frontend build passed, backend `compileall` passed, and `pytest` reported 66 passed with one third-party deprecation warning.

## Verification summary

The final code-validation run listed above passed both jobs. Earlier development runs caught and fixed a missing `useRef` frontend import and a missing `room` variable in the critic/verifier; those fixes are included in the green commit. See [latest workflow runs](https://github.com/PetterRamstad/RoomStudio/actions).

No local Windows/WSL GPU inference was run from this development environment. The deterministic CI tests use temporary images, SQLite stores, and a mocked InSpatio Depth Anything 3 preparation contract. File presence or endpoint reachability is not an inference quality test.

## Phase status

| Phase | Status | Implemented | Remaining acceptance gaps |
|---|---|---|---|
| 0. Baseline and hygiene | **PASS_WITH_LIMITATIONS** | Feature branch, CI, environment example, phased plan, implementation report, model/config documentation, ignored local artifacts | Baseline branch was not executed on the user's workstation; the opt-in scripts `scripts/smoke_test_vision.py`, `scripts/smoke_test_swarmui_inpaint.py`, and `scripts/smoke_test_inspatio.py` need to be run on the workstation |
| 1. Room pipeline and persistence | **PASS_WITH_LIMITATIONS** | SQLite rooms/assets/jobs/design versions/catalog/preferences/agent runs, validated image ingestion, file artifacts, bounded logs, restart recovery, explicit failed-job retry, opaque asset IDs | Retention/cleanup policy is not automated; retry is currently implemented for InSpatio jobs, not every vision job |
| 2. DINO/SAM vision | **PASS_WITH_LIMITATIONS** | Lazy Grounding DINO and SAM2 adapters, configuration status, detection candidates, box-prompt segmentation, stored masks, manual-mask route and review UI | Must confirm the user's exact local config/checkpoint pairs and run real inference; confidence thresholds need evaluation on multiple rooms |
| 3. InSpatio preparation/viewer | **PASS_WITH_LIMITATIONS** | InSpatio-isolated subprocess, per-image DA3 preparation, depth/camera files, distinct provisional orbit/zoom/static matrices, one-job queue, persisted job records, managed MP4 assets and retry | Camera conventions and visual output quality remain unverified on the user's installed commit/GPU; trajectory magnitudes and center-crop effects need visual tuning |
| 4. Catalog and replacement | **PASS_WITH_LIMITATIONS** | Sourced catalog schema, dry-run CSV importer, URL/dimension validation, stored-mask replacement via existing SwarmUI path, immutable design versions | Exact SKU-level visual fidelity is not guaranteed; pixel/perceptual difference metrics and undo/restore UX are not finished; run actual SDXL mask smoke test |
| 5. Preference recommender | **PASS_WITH_LIMITATIONS** | Persisted transparent content-based vector, multi-round choice feedback, reasons/scores, filters, reset with inactive audit history | Needs representative product catalog, diversity/tie/offline evaluation, editable feature weights and richer pairwise rejection analysis |
| 6. Bounded design agent | **PASS_WITH_LIMITATIONS** | Registered deterministic tools, persisted run/event log, critic/risk review, input verifier, approval gate, atomic execution claim, interruption recovery | This is a bounded workflow planner, not a general LLM agent; prompt-injection/adversarial tests, verifier metrics and budget/retry policies need more coverage |
| 7. Integration and DevOps | **PASS_WITH_LIMITATIONS** | UI integration, diagnostics endpoint for SwarmUI/vision/InSpatio, CI for frontend and backend, setup docs, upload limits | Non-local authentication and rate limiting are not implemented; keep API local or behind an authenticated private access layer until hardened |

## Architecture and safety decisions

- SQLite stores metadata; image/video bytes are kept in a separate managed artifact root. API responses use IDs instead of exposing filesystem paths.
- Original source photos are immutable. Generated replacements are saved as new design versions with source/mask/product references.
- Grounding DINO and SAM2 remain optional. Failed/missing models do not prevent use of the manual mask editor.
- A mask must belong to the selected room and match the stored source photo's dimensions. Very small/full-frame masks are rejected as likely mistakes.
- The catalog CSV importer is dry-run by default and only imports new product IDs when passed `--apply`. It validates HTTP/HTTPS URLs, numeric metadata and verified dimensions.
- The agent does not interpret user prompts as tool permissions and cannot run shell commands or use arbitrary paths. A workflow is not allowed to call inpainting before user approval; execution is atomically claimed to prevent duplicate concurrent GPU calls.
- Optional `ROOMSTUDIO_API_TOKEN` protects API routes with a constant-time bearer-token check; CORS preflight remains supported. The frontend token is entered at runtime and is never stored in a `VITE_*` variable.
- InSpatio uses its own configured Python environment. Its single-image preparation creates a fresh depth map and source-camera metadata rather than borrowing depth from a different room-photo template. Spatial input is center-cropped/fitted to 832×480 without stretching. This can crop image edges and should be visible in a production UI.
- SwarmUI inpainting is separate from InSpatio. Generated results are illustrative unless a real product-fidelity evaluation says otherwise.
- No model weights, source datasets, personal photos, private credentials, or generated media were added to Git.
- CI's `npm install` audit currently reports 2 dependency advisories (1 moderate, 1 high). They have not been automatically fixed because an unreviewed force-upgrade could change dependency compatibility; review `npm audit` and apply a tested dependency update before production deployment.

## Files added or materially changed

- `backend/services/room_store.py`: SQLite persistence, managed assets, jobs, catalog, preferences, versions, workflow state and recovery/retry helpers.
- `backend/routes/roomstudio.py`: room, asset, mask, vision, catalog, preference, workflow and version APIs.
- `backend/services/vision.py`: lazy Grounding DINO/SAM2 adapters and readiness report.
- `backend/services/recommender.py`: deterministic content-based preference ranking and reset.
- `backend/services/workflow.py`: registered replacement planner with critic/verifier events and approval.
- `backend/services/inspatio_prepare.py`, `backend/services/inspatio_worker.py`, `scripts/prepare_inspatio_scene.py`: trajectory helpers, per-image depth/camera preparation, persistent jobs and managed video outputs.
- `scripts/import_furniture_catalog.py`, `docs/FURNITURE_CATALOG.md`: safe catalog CSV import.
- `src/RoomStudioWorkflow.tsx`, `src/App.tsx`, `src/styles.css`: connected room/catalog/vision/recommender/agent UI and dependency status.
- `.github/workflows/ci.yml`: frontend build and backend tests on feature branches.

## Local acceptance checklist

Use the user's actual installed paths and don't download checkpoints unless explicitly intended.

1. Confirm CI is green at the final branch commit.
2. Run the app with a temporary or backed-up `ROOMSTUDIO_DB_PATH` and `ROOMSTUDIO_ARTIFACT_ROOT`; upload one image, restart FastAPI, and confirm the room is still listed.
3. Run `GET /api/dependencies/status`. Resolve missing paths before testing any model.
4. With known matching DINO/SAM checkpoints, detect a sofa/table/chair, inspect the box, segment it, and verify the saved mask at original source dimensions.
5. Create a small sourced CSV, run the importer without `--apply`, review errors, then explicitly import only approved rows.
6. Run SwarmUI replacement on one reviewed mask. Compare the source and output and inspect pixels outside the intended mask. Verify a new design version is listed.
7. Run the official InSpatio example in its own environment first. Then submit one nonsquare room photo and verify the worker's logs, depth/camera preparation, job-specific output and managed MP4. Retry one intentional failure using the same job ID.
8. Test the approved agent flow; verify execution is rejected before approval and a second simultaneous execute call gets a conflict instead of starting another generation.
9. Do not expose the local API directly to the public internet. CORS is not authentication; use private authenticated access until API auth and rate limiting are implemented.

## External source checked for InSpatio contract

The upstream InSpatio-World 1.5 README documents the expected checkpoint layout, input resolution of 832×480, prepared-scene depth metadata, camera matrices and `output/<output_id>` results. The implementation follows that repository's scene and depth utilities, but the actual user's local model files remain unverified.

Reference: InSpatio Team. (2026). *InSpatio-World 1.5* [Computer software]. GitHub. https://github.com/inspatio/inspatio-world-v1.5
