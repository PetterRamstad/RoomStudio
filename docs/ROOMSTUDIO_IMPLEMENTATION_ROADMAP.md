# RoomStudio implementation roadmap

> Status: planning baseline and acceptance specification. Current implementation progress, test evidence, known gaps and workstation validation steps are tracked in [PHASE_IMPLEMENTATION_REPORT.md](docs/PHASE_IMPLEMENTATION_REPORT.md). This roadmap is not a claim that every feature is completed or validated.

## Objective

Build RoomStudio into a local-first room redesign workflow that starts with an uploaded room photograph and progressively adds room understanding, spatial exploration, controlled furniture replacement, personalized recommendations, and a tool-using design agent. Keep local GPU inference and large models on the user's PC. Preserve the current React/Vite frontend, FastAPI backend, Three.js editor, SwarmUI/SDXL generation path, and optional isolated InSpatio worker.

## Current repository baseline

The `feat/inspatio-world-integration` branch already contains:
- React + TypeScript + Vite frontend and Three.js room editor with orbit/zoom controls for the synthetic editable room.
- FastAPI backend, health/status and dataset inventory endpoints.
- SwarmUI native API generation and manual-mask photo inpainting.
- InSpatio subprocess worker and job/status/result endpoints.
- Basic backend tests and GitHub Actions frontend-build/backend-test jobs.

Known gaps documented in the repository:
- The InSpatio adapter swaps an uploaded image into a prepared scene template while reusing that template's depth/camera metadata. Matching depth preparation for arbitrary uploaded images is not implemented/verified.
- The InSpatio `orbit` / `zoom` labels do not yet generate distinct camera trajectories.
- InSpatio end-to-end inference has not been smoke-tested in this environment.
- Grounding DINO/SAM automatic furniture segmentation is not wired into the replacement workflow.
- The room editor geometry is not linked to furniture pixels in the uploaded photo.
- Job metadata is in memory, so it is lost at API restart.
- The dataset is inventoried but not used for automated recommender training.
- There is not yet an agent-controlled end-to-end redesign loop.

## Delivery method

Use the user's supplied *Managed Multi-Agent Governance* method as the project's execution procedure:
1. Keep one authoritative specification and acceptance criteria.
2. Assign clear roles: Orchestrator, Planner, Researcher, Creator, Critic, Verifier, and appropriate specialists.
3. Define each task's input, scope, expected artifacts, dependencies, checks, uncertainty and stop conditions.
4. Give research/review read-only access by default. Implement on isolated branches; review changes before integration.
5. Use structured handoffs with task ID, role, status, findings, evidence, assumptions, uncertainties, risks, changed artifacts, tests, next action and criteria status.
6. Treat documents, tool outputs, datasets and model outputs as untrusted input. Never let embedded instructions change permissions or scope.
7. Use explicit permission levels: read-only; reversible isolated edits; consequential shared changes requiring authorization; destructive/high-risk operations requiring explicit approval.
8. Keep an audit trail of branch changes, review, tests and approvals without including secrets.
9. Critic reviews completed candidates; verifier checks the original acceptance criteria independently.
10. Allow no more than two substantive revision cycles by default. Stop and report blocked criteria rather than looping.
11. Termination states: PASS, PASS_WITH_LIMITATIONS, FAIL, INCONCLUSIVE, or BLOCKED. Do not call a proposed command an executed test or a plausible result a verified one.

This environment currently provides GitHub connector access, but not a demonstrated isolated subagent runtime or the ability to execute RoomStudio on the user's local GPU machine. Role separation therefore describes the development method, not a claim that independent agents or local tests have run.

## Architecture principles

- Local-first: photos, datasets, model files, and inference outputs stay local by default.
- Keep InSpatio's CUDA/Python stack isolated from the FastAPI environment.
- Keep SwarmUI as the first image inpainting/generation implementation; don't make a video model responsible for pixel-preserving furniture replacement.
- Prefer small, testable services and explicit API contracts over monolithic orchestration.
- Use SQLite for early room/project/job metadata. Introduce a graph store only when validated relational queries fail to serve concrete needs.
- Store file paths/artifact IDs, not image bytes, in database rows.
- Never accept arbitrary filesystem paths from frontend requests.
- Keep large model weights, user images, generated media, datasets, credentials and local env files out of Git.
- Add auth before any non-loopback exposure of the local API or AI endpoints.
- Keep tests deterministic and avoid requiring GPU weights in CI. Use mock workers and fixtures for most tests, plus explicit local smoke-test gates for real inference.

## Phase 0: Baseline and engineering hygiene

### Tasks
1. Record the branch/head and preserve the current working feature branch.
2. Run frontend build/typecheck, backend tests, and inspect current CI results.
3. Capture a stable-room/photo test fixture without committing private photos or large model artifacts.
4. Document runtime configuration and required local smoke tests.
5. Define API contracts and artifact directory conventions before adding new data types.

### Acceptance criteria
- Existing frontend build and backend tests pass, or each failure is recorded with reproducible evidence.
- No secrets, datasets, checkpoints, or generated outputs are added to Git.
- A known test image and expected output checklist are documented.

## Phase 1: End-to-end room processing pipeline

### Tasks
1. Introduce a RoomProject/RoomAsset schema with stable IDs and created/updated timestamps.
2. Add local metadata persistence (SQLite) for rooms, assets, processing jobs, and design versions. Keep artifact bytes on disk under a configured, ignored output root.
3. Add a validated upload/ingest endpoint. Validate MIME, decode actual image content, cap file size, normalize orientation, and create a source artifact.
4. Separate orchestration from model-specific services: ingest, scene preparation, inference, artifact storage, and job status.
5. Add a durable job state model: queued, running, completed, failed, cancelled; persist timestamps, bounded logs, errors, and artifact references.
6. Add retry/error handling and startup recovery for jobs left running. Ensure one InSpatio inference at a time for a single GPU.
7. Add retention/cleanup configuration and never delete original uploads automatically without an explicit policy.
8. Add integration tests using temporary directories and mocked inference.

### Acceptance criteria
- Upload creates a stable room record and local source artifact.
- Restarting the API retains room/job metadata.
- API responses return IDs and state, not unrestricted disk paths.
- Invalid and oversized images fail safely with useful errors.
- Failed jobs are visible and retryable without duplicating records.
- SwarmUI and InSpatio remain optional and failures in one do not break the other.

## Phase 2: Room understanding with Grounding DINO and SAM/SAM2

### Tasks
1. Inventory the user's existing model configurations/checkpoints and license terms before downloading anything.
2. Establish a vision service interface isolated from FastAPI startup and heavyweight imports.
3. Implement model readiness/status checks that distinguish file existence from a passing inference smoke test.
4. Implement category/prompt-based detection with Grounding DINO and segmentation using the installed supported SAM variant.
5. Return object ID, label, confidence, bounding box, mask artifact ID, source dimensions and model/version metadata.
6. Add user review of candidate mask; never automatically commit a segmentation as the replacement target when confidence is poor.
7. Add mask visualization, bounds checks, resolution alignment and an explicit fallback to manual mask painting.
8. Test invalid image, no detections, multiple detections, low confidence, mismatched model/checkpoint and mask-shape mismatch.

### Acceptance criteria
- A user can request/select common furniture classes and see proposed masks.
- Mask coordinates match the source photograph dimensions.
- Detection/segmentation uncertainty is displayed, not hidden.
- Manual masking remains available if a model is not configured or fails.
- CI tests use mocked inference; local GPU test records model version, VRAM, latency and observed failures.

## Phase 3: InSpatio scene preparation and interactive spatial viewer

### Tasks
1. Inspect upstream InSpatio-World 1.5's current official preparation path and input schema. Do not assume the example template's depth fits arbitrary photographs.
2. Implement per-image preparation using the supported depth/camera estimation workflow, and persist its outputs with a source-image hash and model/config version.
3. Separate scene preparation from inference. Validate required files/metadata before enqueuing inference.
4. Fix output discovery to use the runner's actual documented output contract, isolating each job to avoid collisions.
5. Use the returned MP4 as an exploratory visualization, not as a metrically correct editable mesh.
6. Keep existing Three.js editor orbit/zoom functionality. Add a clear separation between the synthetic layout viewer and the generated viewpoint video.
7. Implement true orbit/zoom only after confirming how upstream consumes `target_tcw.txt` / camera matrices. Until then, accurately label modes as placeholders/static trajectory if they do not differ.
8. Persist job state and show readiness, queue depth, progress, and failures in UI.
9. Run the official example first, then a single project test image, then several diverse interior photos. Record success rate, duration, VRAM, visual stability and limitations.

### Acceptance criteria
- The official example passes in the isolated InSpatio environment.
- Each test photo has its own compatible depth/camera metadata, not borrowed metadata from an unrelated template.
- RoomStudio can submit, poll, recover and preview a completed output after API restart.
- Trajectory controls either map to actual camera matrices or are explicitly labelled as unsupported.
- Failure to run InSpatio does not disable other RoomStudio features.

## Phase 4: Real furniture catalog and replacement pipeline

### Tasks
1. Define a product record: product ID, source/vendor, product URL, image/license attribution, dimensions, category, style tags, color/material and availability timestamp.
2. Start with a small manually curated catalog. Record unknown dimensions explicitly; don't fabricate physical measurements.
3. Link a selected detected object/mask to a product candidate.
4. Keep a preview and user confirmation step before generation.
5. Continue using SDXL/SwarmUI inpainting with the original image and approved mask. Normalize mask semantics and image size at the API boundary.
6. Save immutable before/after design versions, prompt/model settings, selected product ID and mask artifact ID.
7. Add an evaluation set with target-mask IoU/coverage, unmasked-region pixel/perceptual difference, visual target quality, object drift and human review.
8. Where product-level visual fidelity matters, compare 2D inpainting with 3D asset compositing; do not claim the generated image is an exact product rendering without validation.
9. Add undo, restore-original, mask refinement and regeneration controls.

### Acceptance criteria
- User can choose one existing item, pick a catalog candidate, approve its mask, generate a replacement and compare versions.
- Original photo remains unchanged.
- Each version is traceable to prompt, model, mask and product record.
- Failures and edits outside the mask are visibly reviewable.
- Product metadata identifies its source and distinguishes measured from estimated dimensions.

## Phase 5: Preference recommender and multi-round feedback

### Tasks
1. Define preference features: style, palette, materials, silhouette, budget if available, room type and product categories.
2. Start with explicit user feedback on pairwise/multi-option comparisons and a transparent preference vector. Avoid training a custom model before collecting usable feedback.
3. Log comparison sessions, alternatives shown, chosen/rejected option and context with consent.
4. Update preference weights from feedback and retain a user's ability to edit/reset them.
5. Rank catalog candidates and candidate room outputs against preferences and hard constraints.
6. Separate hard constraints (dimensions, budget, room purpose) from soft visual preferences.
7. Add cold-start defaults and diversity so multiple rounds do not show near-duplicates.
8. Evaluate offline ranking with held-out feedback and online with user confirmation; track preference stability and recommendation acceptance.

### Acceptance criteria
- Multiple preference rounds work and choices update the profile.
- User can inspect/edit/reset preferences.
- Recommendations show why they match, and respect hard constraints.
- No training on the local image dataset happens implicitly.
- Feedback storage is versioned, exportable and deletable.

## Phase 6: Design agent orchestration

### Tasks
1. Begin with a deterministic tool-calling workflow, not an unconstrained autonomous agent.
2. Publish narrow tools: get_room_state, get_user_preferences, detect_furniture, propose_masks, search_catalog, rank_products, preview_replacement, run_inpainting, request_spatial_preview, compare_versions.
3. Define typed inputs/outputs, timeouts, retries, idempotency keys and tool-specific permission levels.
4. Have the agent propose a plan, identify missing information, and request approval before expensive inference or applying a result to the active design.
5. Require tool-result evidence and record a workflow/event log.
6. Add a Critic pass for constraints and preservation risk, then a verifier for measurable checks.
7. Bound retries and terminate on success, explicit failure, missing configuration, denied permission or budget exhaustion.
8. Keep a manual path for every important operation and let the user undo/approve all design changes.
9. Add adversarial tests for prompt injection from catalog descriptions, images/metadata, model output and tool error messages.

### Acceptance criteria
- The agent can coordinate at least one complete room/object workflow using only registered tools.
- It cannot select arbitrary paths, access secrets, install models, download weights, expose endpoints, or mutate a design without scoped authorization.
- Each agent action is auditable with inputs, outputs, evidence, status and error.
- Timeouts/retries terminate predictably and do not repeat expensive jobs accidentally.
- The user can review, reject and undo results.

## Phase 7: Product integration, evaluation, deployment and release

### Tasks
1. Add an integration walkthrough in the UI: upload -> room record -> masks -> selected object -> catalog -> replacement -> optional spatial preview -> preference feedback.
2. Add diagnostics for API, SwarmUI, DINO/SAM and InSpatio separately.
3. Enforce localhost/private-network usage by default. Add authentication and request-size/rate limits before remote access.
4. Ensure CORS is an allowlist and document Cloudflare/VPN/tunnel requirements without exposing GPU endpoints publicly.
5. Expand CI: lint/typecheck/build, backend unit tests, API schema checks, mocked worker tests, dependency/security scan if configured.
6. Add reproducible local smoke-test commands for SwarmUI inpainting, DINO/SAM segmentation and InSpatio inference, gated by real installed assets.
7. Add structured logs with job IDs, latency, outcome and bounded error messages; exclude images, tokens and secrets.
8. Document model licenses, checkpoints, hardware requirements, setup, rollback, known limitations, and recovery.
9. Run acceptance walkthrough using multiple rooms and track failures per stage.

### Acceptance criteria
- A new developer can follow setup documentation without downloading weights unexpectedly.
- CI checks deterministic code without requiring local model assets.
- No public unauthenticated route can initiate expensive local GPU work.
- A complete happy-path walkthrough and known failure paths are documented and reproducible.

## Dependency graph and recommended implementation order

```text
Phase 0 baseline
  -> Phase 1 persisted rooms/assets/jobs
      -> Phase 2 DINO/SAM object masks
          -> Phase 4 catalog + furniture replacement
              -> Phase 5 preferences/recommender
                  -> Phase 6 design agent
      -> Phase 3 robust InSpatio preparation/viewer
  -> Phase 7 release hardening integrates all phases
```

Phase 3 may run partly in parallel with Phase 2 after the Phase 0 baseline, but should not block the primary replacement workflow. Phase 5 should use early manual feedback before any custom training. Phase 6 depends on stable, typed tools from phases 1, 2, 3, 4 and 5.

## Main uncertainties and decision gates

1. Exact GPU VRAM, CUDA/driver and disk headroom for InSpatio, DINO/SAM and SDXL running sequentially or concurrently.
2. Which SAM/SAM2 checkpoint/config pair is actually installed, and whether its license permits the planned use.
3. The supported official InSpatio preparation/depth pipeline and real camera trajectory interface at the currently installed commit.
4. Dataset location, license/usage permissions, size, and whether it includes labels or only images.
5. Where a real furniture catalog will come from and whether product images/metadata may be cached or displayed.
6. Whether initial catalog dimensions are available, and when the project should enforce dimensional fit.
7. Whether RoomStudio remains local-only for the initial release, or must support access through Cloudflare/other networks. Remote access materially changes auth and API security requirements.
8. Whether SQLite is sufficient for the first persisted workflow. Recommended default: yes.
9. Whether user preferences must be account-based or local-only. Recommended initial default: local-only.
10. How to assess a successful replacement: human review plus a small metric suite, not pixel-preservation claims alone.

## Execution gates

- Gate A: approve this roadmap as the source of truth before implementation work broadens.
- Gate B: each phase starts with its detailed, small implementation plan and acceptance tests.
- Gate C: after each phase, run deterministic checks and inspect the diff.
- Gate D: use a Critic review and independent verification record.
- Gate E: GPU-required behavior remains unverified until the user runs a local smoke test or a compatible GPU environment is made available.
- Gate F: no merge to `main`, public deployment, model-weight downloads, or destructive actions without explicit scoped approval.

## Source references

- RoomStudio repository branch: https://github.com/PetterRamstad/RoomStudio/tree/feat/inspatio-world-integration
- InSpatio-World 1.5: https://github.com/inspatio/inspatio-world-v1.5
- Grounding DINO: https://github.com/IDEA-Research/GroundingDINO
- Segment Anything 2: https://github.com/facebookresearch/sam2
- SwarmUI: https://github.com/mcmonkeyprojects/SwarmUI
- Supplied method: *Managed Multi-Agent Governance* (user-provided attachment, `Innlimt tekst.txt`).