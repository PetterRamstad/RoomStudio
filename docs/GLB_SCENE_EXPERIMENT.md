# RoomStudio GLB scene interoperability experiment

## Purpose

This experiment tests browser-local GLB export/import using RoomStudio's existing Three.js scene. It is a technical gate before attempting 3D Jutsu interoperability. It does not integrate a third-party service, add backend routes, upload files, or change the image-editing pipeline.

## Current scope

- Export the current room dimensions and furniture layout to binary GLB.
- Import a local binary .glb file into a separate preview viewer.
- Navigate imported scenes with orbit and zoom controls.
- Display mesh/object/material counts, bounding dimensions, and a bounded list of names.
- Keep imported scene data isolated from editable RoomStudio state.
- Validate extension, a 25 MiB size ceiling, GLB magic/version/declared length, and that imported scenes contain measurable meshes.

The importer supports self-contained binary GLB files only. External .gltf files and external resource references are outside this initial experiment.

## Architecture

- src/services/glb/roomScene.ts: shared deterministic room/furniture geometry builder. Both the existing planner and exporter use the same furniture construction.
- src/services/glb/exportGlb.ts: constructs a temporary export scene and invokes Three.js GLTFExporter.
- src/services/glb/importGlb.ts: validates and parses GLB files, collects diagnostics, and disposes imported resources.
- src/features/files/GlbPanel.tsx: controls, status messages, and diagnostics.
- src/features/files/GlbSceneViewer.tsx: isolated Three.js viewer with automatic bounds-based camera framing.
- src/features/planner/ThreeRoom.tsx: existing planner viewer, updated to reuse the shared geometry builder while retaining its renderer and controls lifecycle.
- src/features/files/FilesDialog.tsx and src/styles/files.css: the dialog that contains the panel.

The import path is browser-local. No GLB bytes are sent to the API. The imported scene is preview-only and is never mapped back to furniture state.

## Run locally

Use the existing workflow:

    npm ci
    npm run build

Start the application with the usual Vite command, open Planner, and scroll to 3D scene interoperability.

## Manual acceptance checklist

1. Export the default room to roomstudio-scene.glb.
2. Confirm the download is non-empty and reports a successful export.
3. Import that same file using Import GLB.
4. Verify the preview renders a room and orbit/zoom work.
5. Check diagnostics for meshes, objects, materials, bounding dimensions, and names.
6. Change furniture position, size, or color in the planner and export again. Verify the new GLB reflects the current layout.
7. Import a second GLB and verify the viewer and diagnostics update without duplicate canvases.
8. Clear the preview and verify the planner layout is unchanged.
9. Try a renamed non-GLB file, an empty file, a malformed GLB, and a file above the limit. Verify readable errors and that a valid preview remains intact.
10. Switch between Planner and Furniture editor and verify photo, mask, generation, and InSpatio controls continue working.
11. Repeat import/clear and export several times and check the browser console for WebGL errors or resource warnings.
12. Run the build and backend regression suite.

## Known limitations

- Current furniture is procedural block geometry, not a catalog-quality model or reconstruction from a photograph.
- GLB does not replace RoomStudio's JSON layout export. JSON remains the application-specific editable layout representation.
- Diagnostics are descriptive, not a full conformance/security audit of arbitrary glTF content.
- The 25 MiB limit is a conservative starting point, not a measured universal browser limit.
- External GLB assets can vary in materials, extensions, units, and complexity. Large or adversarial files remain a browser parsing risk.
- Arbitrary imported meshes are not reconstructed into editable RoomStudio furniture objects.
- Visual parity can vary across viewers because tone mapping, lighting, and material support differ.

## DevOps and dependency policy

- Reuses the already pinned Three.js dependency and its example modules. No package or lockfile change is intended.
- No backend route, environment variable, model download, GPU process, database migration, or deployment configuration is required.
- Existing CI should validate the strict TypeScript build and backend tests. CI cannot replace manual WebGL round-trip testing.
- Do not commit sample user rooms, generated GLB files, source photos, model weights, or local configuration.
- Keep this experiment isolated from image editing and the InSpatio worker.

## Decision gate before 3D Jutsu

Proceed only after the local round-trip test succeeds and an independent viewer confirms the file is valid. Then investigate the current official 3D Jutsu workflow and determine whether it accepts/imports GLB and can export scene data with useful geometry, object structure, and camera information. Do not assume those capabilities from a product demo or video output alone.

If a modified GLB can be exported, compare it with the original using object/mesh counts, bounding boxes, materials, transforms, and visual inspection. Camera control may be a separate deliverable from editable geometry and should be evaluated separately.

## References

Khronos Group. (n.d.). *glTF 2.0 specification*. https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html

Three.js. (n.d.-a). *GLTFExporter*. https://threejs.org/docs/pages/GLTFExporter.html

Three.js. (n.d.-b). *GLTFLoader*. https://threejs.org/docs/pages/GLTFLoader.html
