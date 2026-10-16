# RoomStudio 3D Jutsu GLB Interoperability Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver a safe, manually operated GLB workflow between RoomStudio and 3D Jutsu that supports export, compatibility inspection, and isolated preview of a returned GLB without modifying the editable room.

**Architecture:** Extend the existing GLB experiment rather than adding a parallel pipeline. RoomStudio remains the source of truth for editable room state; returned GLBs are validated and displayed in a separate preview, while JSON layout import/export remains unchanged. Handoff to 3D Jutsu stays manual and no automated apply/mapping is introduced.

**Tech Stack:** React 18, TypeScript, Vite, Three.js 0.175, existing GLB exporter/importer, existing backend Python test suite where backend files are touched.

**Spec:** `docs/superpowers/specs/2026-10-17-roomstudio-3d-jutsu-glb-integration-design.md`

## Global Constraints

- The initial handoff between RoomStudio and 3D Jutsu is manual and file-based.
- RoomStudio's editable room and JSON layout import/export remain the source of truth.
- Imported GLB scenes remain isolated from editable RoomStudio state.
- The existing 25 MiB GLB size ceiling and binary GLB validation rules remain in effect.
- Self-contained binary `.glb` files are in scope; standalone `.gltf` and external resource references are out of scope.
- Do not add backend routes, cloud uploads, databases, external services, GPU workloads, or deployment changes for this workflow.
- Avoid new dependencies unless a concrete need is demonstrated and approved.
- Do not automatically map imported meshes to editable furniture or apply imported geometry.
- Do not log file contents, secrets, tokens, or unnecessary sensitive local paths.

## Review Focus

- Malformed or truncated GLB headers: reject the file with actionable feedback and preserve the current room.
- Oversized files above 25 MiB: reject before expensive parsing.
- Valid GLB with no measurable meshes: reject or report as unsupported without crashing.
- Parsing or WebGL rendering failure: show a recoverable error and allow preview cleanup.
- Importing, replacing, or clearing a preview: never mutate editable furniture state or JSON layout data.

---

## File and Responsibility Map

- `src/services/glb/importGlb.ts`: binary GLB validation, parsing, and safe import failure behavior.
- `src/services/glb/exportGlb.ts`: existing export path; modify only if compatibility checks identify a concrete defect.
- `src/services/glb/roomScene.ts`: shared deterministic scene builder; preserve shared geometry behavior.
- `src/components/glb-experiment/GlbExperimentPanel.tsx`: manual export/import controls, workflow guidance, validation and error status.
- `src/components/glb-experiment/GlbSceneViewer.tsx`: isolated preview, orbit/zoom, scene statistics, cleanup and rendering errors.
- `src/App.tsx`, `src/ThreeRoom.tsx`, `src/styles.css`: touch only where necessary to integrate or clarify the experiment UI.
- Existing frontend test infrastructure, if present: add focused tests for validation and state isolation. First inspect `package.json` and repository test conventions; do not assume a test runner that is not installed.
- `docs/GLB_SCENE_EXPERIMENT.md`: update with verified 3D Jutsu compatibility findings and manual steps after implementation.
- No backend changes are expected. If implementation unexpectedly requires backend changes, stop and revisit scope before adding routes or services.

---

### Task 1: Inspect the current GLB implementation and establish a baseline

**Files:**
- Read: `docs/GLB_SCENE_EXPERIMENT.md`
- Read: `package.json`
- Read: `src/services/glb/roomScene.ts`
- Read: `src/services/glb/exportGlb.ts`
- Read: `src/services/glb/importGlb.ts`
- Read: `src/components/glb-experiment/GlbExperimentPanel.tsx`
- Read: `src/components/glb-experiment/GlbSceneViewer.tsx`
- Read: `src/App.tsx`, `src/ThreeRoom.tsx`, and relevant styles
- Inspect: existing tests and CI workflows, if any

- [ ] **Step 1: Confirm branch and worktree state**

Run `git status --short --branch` and `git log -5 --oneline`. Confirm the intended feature branch and preserve any user changes.

- [ ] **Step 2: Inspect the current GLB flow**

Trace export from editable room state through the shared scene builder; trace import from file selection through validation, parsing, preview ownership, and cleanup. Record exact existing behavior before changing it.

- [ ] **Step 3: Inspect test and CI conventions**

Read `package.json`, lockfiles and workflow files. Identify existing test commands and CI checks. Do not add a new test dependency at this stage.

- [ ] **Step 4: Run baseline checks**

Run `npm ci` only if dependencies are not already installed or the lockfile needs validation. Run `npm run typecheck` and `npm run build`. Record current warnings and failures separately from new regressions.

**Expected result:** a verified map of current behavior, test commands, and any gaps between implementation and the approved spec. No code changes in this task.

### Task 2: Pin GLB validation and error behavior

**Files:**
- Modify if needed: `src/services/glb/importGlb.ts`
- Test: use the repository's existing frontend test location and runner if available; otherwise document the test-runner gap and prefer extracting pure validation logic for testability without adding a dependency.

**Interfaces:**
- Preserve the existing public import interface unless inspection proves a focused API change is needed.
- Keep validation outcomes explicit enough for the UI to distinguish invalid format, size limit, unsupported/empty geometry, parse failure, and rendering failure.

- [ ] **Step 1: Add focused failing tests using the existing test framework**

Cover at least: invalid magic/header, truncated or inconsistent declared length, unsupported version, file larger than 25 MiB, empty/no-measurable-mesh scene, and valid self-contained GLB. Each rejection test must assert a controlled error outcome, not an uncaught exception.

- [ ] **Step 2: Run the focused tests and confirm they fail for the intended reasons**

Use the exact test command discovered in Task 1. If no frontend test runner exists, do not claim automated frontend tests were run; document the gap and use pure-function checks only if supported by existing tooling.

- [ ] **Step 3: Implement only missing validation behavior**

Keep validation ahead of expensive parsing where possible. Preserve the existing 25 MiB ceiling and binary GLB-only scope. Avoid broad refactoring of the Three.js loader.

- [ ] **Step 4: Re-run focused tests and frontend typecheck**

Run the relevant test target and `npm run typecheck`. Confirm all invalid cases fail safely and valid GLB remains accepted.

- [ ] **Step 5: Commit the validation change**

Use a focused message such as `fix: harden GLB import validation` and include only files for this task.

### Task 3: Make preview isolation and cleanup explicit

**Files:**
- Modify if needed: `src/components/glb-experiment/GlbSceneViewer.tsx`
- Modify if needed: `src/components/glb-experiment/GlbExperimentPanel.tsx`
- Modify integration only if required: `src/App.tsx`, `src/ThreeRoom.tsx`
- Test: existing frontend test locations if available

**Interfaces:**
- Editable furniture state remains owned by the existing RoomStudio editor.
- The preview consumes an imported Three.js scene and inspection metadata; it must not write imported objects back to editable room state.
- Preview cleanup must dispose of owned Three.js resources and event listeners without disposing shared editor resources.

- [ ] **Step 1: Add a regression test for preview isolation if the current test infrastructure supports component/state tests**

Assert that importing and clearing a preview does not change the editable furniture/layout state. If no component test infrastructure exists, record the missing automated coverage and define the equivalent manual check.

- [ ] **Step 2: Run the test and verify it catches an isolation regression**

Use the discovered test runner; do not introduce a new dependency solely for this test unless approved.

- [ ] **Step 3: Implement the smallest isolation/cleanup fix needed**

Ensure preview data is stored independently, and that closing/replacing a preview releases viewer-owned geometries, materials, renderer resources, and listeners. Do not alter the JSON layout state.

- [ ] **Step 4: Verify error and cleanup paths**

Check malformed import, failed parse/render, repeated import, clear preview, and component unmount. Errors must leave the editable room usable.

- [ ] **Step 5: Run typecheck/build and commit**

Run `npm run typecheck` and `npm run build`. Commit only the isolated preview/cleanup change.

### Task 4: Clarify the manual 3D Jutsu handoff in the UI

**Files:**
- Modify: `src/components/glb-experiment/GlbExperimentPanel.tsx`
- Modify styles only if needed: `src/styles.css`
- Modify: `docs/GLB_SCENE_EXPERIMENT.md` after observed compatibility tests

**Interfaces:**
- Export action uses the existing GLB exporter.
- Import action uses the existing validator/importer.
- The UI must not imply automatic connection to or control of 3D Jutsu.

- [ ] **Step 1: Define the UI copy and state expectations**

The UI should clearly separate Export, Inspect/Import, and Preview. Explain that the user must manually open the downloaded GLB in 3D Jutsu and manually select a returned GLB if the tool can export one.

- [ ] **Step 2: Implement the minimum UI changes**

Reuse existing controls and status patterns. Display validation status and errors, and provide a clear close/clear-preview action. Keep the interface explicit about preview-only behavior.

- [ ] **Step 3: Verify accessible and recoverable states**

Manually verify keyboard-operable controls, clear labels, loading/error/success states, repeated import, and clear preview. Avoid a status that claims success before parsing/rendering has completed.

- [ ] **Step 4: Run typecheck/build and commit**

Run `npm run typecheck` and `npm run build`. Commit the UI changes with a focused message.

### Task 5: Perform and document 3D Jutsu compatibility verification

**Files:**
- Update: `docs/GLB_SCENE_EXPERIMENT.md`

- [ ] **Step 1: Export a representative room**

Include several furniture objects and non-default room dimensions. Record whether export completes and the resulting file size.

- [ ] **Step 2: Load and inspect the GLB in 3D Jutsu**

Verify the actual available workflow. Record whether geometry, hierarchy, materials, transforms, and scale are usable for inspection. Treat camera controls and re-export as unknown until observed.

- [ ] **Step 3: Test a returned GLB if 3D Jutsu supports export**

Import the returned file into RoomStudio. Compare available object/mesh/material counts, bounds, visible geometry, and any observable transform/material changes. Do not claim round-trip compatibility solely because both files load.

- [ ] **Step 4: Record observed outcomes and limitations**

Update `docs/GLB_SCENE_EXPERIMENT.md` with date, environment, exact steps, actual outcomes, and unresolved limitations. If a return/export operation is unsupported, document that fact and retain export-and-inspect as the supported initial workflow.

- [ ] **Step 5: Review documentation for unsupported claims**

Ensure the docs distinguish verified behavior from planned or unsupported behavior. Commit the compatibility findings.

### Task 6: End-to-end regression verification

**Files:**
- No code changes expected unless verification reveals a defect.
- Update documentation only to record actual outcomes.

- [ ] **Step 1: Run the complete frontend checks**

Run `npm run typecheck` and `npm run build`. If repository CI defines additional relevant checks, run those too.

- [ ] **Step 2: Run backend tests only if backend files changed or the existing CI requires them**

Use the repository's documented test command and environment. Do not print, copy, or commit tokens from local environment files. If tests require environment isolation, configure non-secret test values rather than exposing credentials.

- [ ] **Step 3: Run browser manual regression checks**

Verify:
1. Export a representative room to GLB.
2. Load and inspect it in 3D Jutsu.
3. If supported, return a modified GLB and load it in RoomStudio preview.
4. Orbit and zoom; inspect scene statistics.
5. Clear the preview and confirm the editable room remains unchanged.
6. Test invalid, empty, malformed, and oversized files.
7. Confirm JSON layout export/import still works.
8. Confirm normal editing and existing image-related workflows still work.

- [ ] **Step 4: Inspect the final diff**

Run `git diff --check`, inspect `git status --short`, review the full diff, and confirm no environment files, credentials, generated assets, unrelated refactors, or unnecessary lockfile changes are included.

- [ ] **Step 5: Report verified results and unresolved issues**

List exact commands run, pass/fail outcomes, manual checks completed, compatibility observations, and known limitations. Do not mark a check passed without evidence.

## Completion Checklist

- [ ] Existing GLB export is reused.
- [ ] Binary GLB validation is safe and keeps the 25 MiB limit.
- [ ] Imported scene preview remains isolated from editable state.
- [ ] Preview cleanup and failures are recoverable.
- [ ] UI describes the manual handoff accurately.
- [ ] 3D Jutsu compatibility results are documented from observation.
- [ ] JSON import/export and core editing remain functional.
- [ ] Typecheck/build and applicable automated tests pass.
- [ ] Manual verification and known limitations are documented.
- [ ] Final diff is focused and contains no secrets or unintended infrastructure changes.
