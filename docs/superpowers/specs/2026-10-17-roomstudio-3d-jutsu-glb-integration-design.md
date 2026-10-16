# RoomStudio and 3D Jutsu GLB Interoperability Design

- **Status:** Design approved in conversation; awaiting written-spec review
- **Date:** 2026-10-17
- **Repository:** `PetterRamstad/RoomStudio`
- **Target branch:** `feat/glb-scene-experiment-improvements`
- **Related document:** `docs/GLB_SCENE_EXPERIMENT.md`

## 1. Purpose

Define a safe, testable first-stage workflow for using RoomStudio's existing GLB export/import experiment with 3D Jutsu. The immediate goal is to load and inspect a RoomStudio scene in 3D Jutsu, and, if the tool supports producing a suitable result, manually return that GLB to RoomStudio for isolated preview.

This is an interoperability step, not a commitment to automated synchronization or round-trip reconstruction of editable furniture.

## 2. Goals

- Reuse RoomStudio's existing GLB export, validation, import, and preview functionality.
- Establish a manual file-based workflow between RoomStudio and 3D Jutsu.
- Validate returned files before parsing and displaying them.
- Keep returned scenes isolated from the editable RoomStudio room.
- Provide enough scene inspection information to evaluate compatibility.
- Preserve the existing JSON layout import/export workflow as the editable project format.
- Verify actual 3D Jutsu capabilities instead of assuming import, editing, camera, or export features exist.

## 3. Non-goals

The initial integration will not:

- Add an API, backend route, cloud upload, external service integration, database, or background worker.
- Automatically launch or control 3D Jutsu.
- Automatically synchronize changes between RoomStudio and 3D Jutsu.
- Map arbitrary imported GLB meshes back to editable RoomStudio furniture.
- Replace JSON layout persistence with GLB.
- Change RoomStudio's image editing or image generation pipeline.
- Add dependencies or alter deployment configuration without a demonstrated requirement.
- Treat camera/viewpoint changes as editable furniture changes.

## 4. Architecture and ownership

### 4.1 RoomStudio remains the source of truth

The RoomStudio editor owns the editable room dimensions, furniture placement, and application state. Existing JSON layout import/export remains the standard way to save and restore editable layouts.

The GLB is an interchange and visualization artifact. Importing a returned GLB must not mutate the editable room.

### 4.2 Reuse existing GLB services

The implementation should build on the architecture described in `docs/GLB_SCENE_EXPERIMENT.md`:

- `src/services/glb/roomScene.ts`: shared deterministic room/furniture geometry builder.
- `src/services/glb/exportGlb.ts`: GLB export.
- `src/services/glb/importGlb.ts`: local GLB validation and import.
- `src/components/glb-experiment/GlbExperimentPanel.tsx`: experiment controls and status.
- `src/components/glb-experiment/GlbSceneViewer.tsx`: isolated scene preview.
- `src/ThreeRoom.tsx` and `src/App.tsx`: existing scene and application integration points, changed only as required.

These are intended reuse points, not a requirement to modify every listed file. Implementation should inspect current code and keep changes focused.

### 4.3 Manual handoff boundary

The initial workflow is:

1. Prepare the room in RoomStudio.
2. Export a binary GLB using the existing exporter.
3. Open the file manually in 3D Jutsu through its supported workflow.
4. Inspect the scene and verify which operations the tool actually supports.
5. If 3D Jutsu can export a suitable modified GLB, save it locally.
6. Import the returned GLB into RoomStudio's isolated preview.
7. Inspect and compare the returned scene without applying it to editable room state.

If 3D Jutsu cannot export a suitable result, the workflow still supports the export-and-inspect compatibility test. The implementation must document that limitation rather than inventing an automated return path.

## 5. File validation and safe loading

Reuse and preserve the existing import validation rules. The current experiment defines a 25 MiB size ceiling and checks the binary GLB extension, magic value, version, declared length, and measurable mesh geometry. Self-contained binary `.glb` files are in scope; standalone `.gltf` files and external resource references are not.

Before a returned file is displayed, the workflow should:

- Validate the extension and file size.
- Validate the GLB header, supported version, and declared file length.
- Parse the scene and confirm it contains measurable geometry.
- Handle parse and render errors without crashing the editor.
- Display actionable feedback when a file is invalid or unsupported.

A failed import must not alter the editable room or corrupt the currently selected layout. The implementation should follow existing validation behavior unless testing demonstrates a specific gap.

## 6. Isolated preview and scene inspection

The returned GLB must be loaded into a scene separate from RoomStudio's editable scene. The preview should offer:

- Orbit and zoom controls.
- Mesh, object, and material counts where available.
- Scene bounds or dimensions.
- A bounded list of object names when available.
- Clear loading, success, empty, and error states.
- A way to clear or close the preview without changing the editable room.

Imported geometry, hierarchy, materials, transforms, and units may differ from the exported source. The application should expose useful inspection data where practical, but must not imply that imported objects correspond to RoomStudio furniture unless that relationship is established.

The original exported GLB should remain a local file under user control. No automatic upload or persistence of imported files is required.

## 7. Comparison and apply policy

The first version is inspection-first. It may report differences that can be determined reliably, such as scene bounds and mesh/object/material counts. It should not claim semantic equivalence based only on those counts.

Applying a returned scene to the editable room is out of scope for this stage. Any future apply operation requires a separately reviewed design and reliable object mapping, including identity, dimensions, transforms, and a clear policy for additions, removals, and unsupported geometry. If safe mapping cannot be established, the result remains preview-only.

The UI must clearly distinguish the editable room from the imported preview. Discarding a preview must leave the editable room unchanged.

## 8. User experience

Keep the workflow in a dedicated 3D Scene Experiment section, reusing the existing experiment panel where possible. Group actions by purpose:

- **Export:** export the current room and provide concise manual handoff instructions.
- **Inspect:** choose a returned GLB and show validation status and available scene statistics.
- **Preview:** render the imported scene with orbit/zoom controls and a clear action to close or clear the preview.

Do not add controls that imply direct 3D Jutsu automation, remote connectivity, or automatic application of changes unless those capabilities are implemented and separately approved.

## 9. 3D Jutsu compatibility verification

The following are verification targets, not assumed capabilities:

- Can the tool load the exported binary GLB?
- Are geometry, object hierarchy, materials, transforms, and approximate scale preserved sufficiently for inspection?
- Are camera or viewpoint controls available, and are they relevant to this workflow?
- Can the tool export a modified scene as a self-contained GLB?
- If it can export, can the result be loaded and meaningfully compared in RoomStudio?

For a returned GLB, compare available evidence such as geometry visibility, object/mesh counts, bounds, materials, transforms, and visual appearance. Record observed differences and limitations. Do not infer successful round-trip editing solely because both files load.

## 10. Failure handling and security

- Invalid, malformed, oversized, or unsupported files must fail with clear user-facing feedback.
- Import and render failures must not modify the editable layout.
- Unsupported scene content should be reported where detectable, not silently treated as fully compatible.
- Preserve the original export if a returned file fails validation.
- Avoid logging file contents or sensitive local paths unnecessarily.
- Never include secrets, tokens, environment files, or credentials in source control or diagnostics.
- Do not add network transfer or upload behavior to the manual workflow.

## 11. DevOps and maintainability

- Work on the dedicated feature branch and use small, reviewable commits.
- Reuse existing modules and established repository patterns.
- Avoid new dependencies unless a concrete need is documented and approved.
- Do not introduce new backend endpoints, databases, external services, GPU workloads, or deployment changes for the initial workflow.
- Keep validation, import, and preview responsibilities modular and independently testable.
- Document manual checks that cannot be automated and preserve the existing JSON workflow.
- Keep generated assets and local configuration out of commits unless they are intentionally small, licensed test fixtures required by the test suite.

## 12. Verification strategy

### Automated checks

Add or update focused tests for:

- GLB header/version/declared-length validation.
- Empty, malformed, oversized, and unsupported input handling.
- Rejection of scenes without measurable geometry.
- Import failure behavior and preview cleanup.
- Isolation of imported preview state from editable room state.
- Regression protection for JSON layout import/export.

Use existing test infrastructure and scripts. Do not add a testing dependency solely for this feature unless necessary.

### Frontend and regression checks

Run the repository's relevant checks, including the existing frontend typecheck/build and applicable backend tests if backend code is touched. Check for unrelated changes and dependency/lockfile churn.

Manually verify in a browser:

1. Export a representative room to GLB.
2. Load and inspect that file in 3D Jutsu.
3. If supported, return a modified GLB and import it into the isolated preview.
4. Orbit and zoom the preview and inspect available scene statistics.
5. Clear the preview and confirm the editable room is unchanged.
6. Try invalid, empty, and oversized files.
7. Confirm JSON layout export/import still works.
8. Confirm ordinary editing and existing core workflows remain functional.

Record build/test outcomes, browser checks, compatibility observations, and unresolved limitations. A successful build alone does not establish end-to-end compatibility.

## 13. Definition of done

The initial integration is complete when:

- RoomStudio exports GLB through the existing service.
- The exported GLB can be loaded and inspected in the tested 3D Jutsu workflow, or a reproducible incompatibility is documented with a clear limitation.
- A suitable returned GLB, if the tool supports producing one, can be validated and previewed independently.
- Importing, inspecting, and discarding a preview never modifies the editable room.
- Invalid and unsupported inputs fail safely with useful feedback.
- Existing JSON layout import/export and core editing workflows still work.
- Relevant automated checks and frontend build/typecheck pass.
- Manual compatibility checks and known limitations are documented.
- No unintended secrets, dependency changes, backend routes, or deployment changes are introduced.

## 14. Future decision gate

Only after the manual workflow has been verified should the project consider further integration. Potential future work includes improved visual comparison, camera/viewpoint handoff, more robust metadata mapping, or automation. Each requires evidence from the tested 3D Jutsu workflow and a separately reviewed scope. Automatic application of imported geometry must not be added as an incidental extension of this experiment.
