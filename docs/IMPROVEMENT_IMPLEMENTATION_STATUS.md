# RoomStudio improvement implementation status

**Base branch:** `feat/roomstudio-phases-0-7`  
**Implementation branch:** `feat/roomstudio-improvements-implementation`  
**Status:** Implemented changes are committed to the branch. Build, tests, browser validation and local inference still need verification.

This document follows the proposed implementation plan. It distinguishes code changes from validation that requires executing the application.

## Changes committed

### Phase A: Reliability and security

- Added explicit `ROOMSTUDIO_DEPLOYMENT_MODE=local|remote` configuration. Local mode restricts API and asset access to loopback callers, which also helps prevent accidental exposure if the server is bound to a wider network interface.
- Remote mode refuses startup without `ROOMSTUDIO_API_TOKEN` and explicit `CORS_ORIGINS`; wildcard CORS is rejected. Bearer-token policy is applied to API routes and asset downloads.
- Added a configurable request Content-Length guard and pre-decode base64-size validation for image data URLs. `ROOMSTUDIO_MAX_REQUEST_BYTES` defaults to 45 MiB and `ROOMSTUDIO_MAX_UPLOAD_BYTES` defaults to 15 MiB per image.
- Added a shared frontend API client for authenticated JSON requests, binary downloads, network failures, non-JSON failures and HTTP status details.
- Made InSpatio status polling cancellable, retryable after transient network failures and resumable using the retained job ID. Browser polling has a bounded deadline that does not mark a server-side job as failed.
- Added a Three.js cleanup helper to dispose discarded geometry and materials before rebuilding the furniture group.
- Updated CI to use `npm ci`, Node/npm caching, explicit Python dependency setup and backend test/compile checks.

### Phase B: Editing and result review

- Reworked mask drawing to keep pointer and stroke state in refs, handle pointer cancellation/lost capture, provide a brush cursor and overlay-opacity control, and preserve mask dimensions in source-image coordinates.
- Added bounded Undo/Redo history, clear behavior, plus zoom and pan modes and a fit-to-view control.
- Added an interactive before/after reveal slider and actions to revisit the mask, design brief or product selection.
- Improved image-preview keyboard behavior with Escape-to-close, initial focus, a focus trap and focus restoration.
- The existing optional DINO/SAM2 proposal path and saved design-version workflow remain in place.

### Phase C: Frontend and usability

- Added truthful polite status semantics for API messages and accessibility improvements for image previews and mask controls.
- Added responsive CSS for the before/after comparison and mask controls.
- Added top-level Planner and Furniture editor workspace navigation. The controls are hidden by workspace mode rather than unmounted, so source image and mask component state are preserved when switching views. The full information-architecture refinement and automated browser end-to-end suite are **not complete**.

### Phase D: Recommendations and evaluation

- Added explicit feedback types: `choose`, `like`, `dislike`, and `not_interested`. Older SQLite databases are migrated with a default positive `choose` type, preserving existing feedback records.
- Feedback events remain separate from the derived preference vector. Positive feedback increases matching weights; negative feedback decreases weights, and reset continues to deactivate active events without deleting history.
- Added deterministic diversity reordering for the visible recommendation round. It keeps the first-ranked item first, promotes candidates with distinct category/metadata when possible and retains all candidates after the round.
- Added CPU-only image evaluation for mask coverage, changes outside the mask and approximate target-color adherence, with deterministic unit tests and JSON run metadata.
- Updated deployment, recommendation and evaluation documentation.

## Verification required

The GitHub connector can write commits and inspect CI status, but it does not execute a local checkout in the user's SwarmUI/GPU environment. Do not treat the following as verified until the checks actually pass:

```bash
npm ci
npm run build
python -m pip install -r backend/requirements.txt
python -m pytest -q
```

The CI workflow runs the frontend build, Python compile checks and backend tests. Review its status on the pull request.

Before merging, manually smoke-test the existing local SwarmUI furniture-replacement path, mask alignment at normal and zoomed views, repeated 3D furniture edits, InSpatio cancellation/resume, narrow-screen layout, keyboard-only operation and remote-mode startup with valid/invalid bearer tokens. Local model weights and GPU inference remain optional for routine CI.

## Remaining plan items

- Add or configure browser end-to-end tests once the team chooses a compatible test framework and can regenerate the lockfile reproducibly.
- Run a structured visual evaluation on a fixed, permission-cleared image/mask set and compare repeated results with the same model, prompts, seeds and configuration.
- Finish manual accessibility and responsive checks, including high-zoom mask edges and touch input. Use `docs/SMOKE_TEST_CHECKLIST.md` for the release smoke test.
- Revisit request deadlines, persistent job reconnection and operational recovery after observing the actual local workflows.
