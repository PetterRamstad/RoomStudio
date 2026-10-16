# GLB experiment acceptance checklist

Use this after running the application locally. This is a manual browser/WebGL test plan, not an automated test report.

## Export/import round trip

- [ ] Export default room as binary GLB.
- [ ] File downloads and has a plausible non-zero size.
- [ ] Import the downloaded file successfully.
- [ ] Preview contains floor, walls, and current furniture.
- [ ] Orbit and zoom work and the camera frames the scene.
- [ ] Diagnostics show meshes, objects, materials, dimensions, and names.
- [ ] Export after changing a furniture dimension, position, or color and confirm the change appears after import.
- [ ] Import a second GLB and confirm the previous preview is replaced.
- [ ] Clear preview and confirm the editable room is unchanged.

## Error handling and lifecycle

- [ ] Empty file is rejected.
- [ ] Non-GLB file renamed with a .glb extension is rejected by header validation.
- [ ] Incorrect GLB version or declared length is rejected.
- [ ] Oversized file is rejected before parsing.
- [ ] Failed import shows an accessible status message.
- [ ] Repeated import and clear does not leave duplicate canvases.
- [ ] Browser console has no uncaught parser or WebGL errors.

## Existing functionality

- [ ] Existing JSON export works.
- [ ] Floor plan editing still works.
- [ ] Furniture dimensions, positions, and colors still update the 3D planner.
- [ ] Photo upload and mask editor still work.
- [ ] Existing SwarmUI furniture replacement remains unchanged.
- [ ] Existing generated-result review remains unchanged.
- [ ] InSpatio remains optional and independent.
- [ ] npm run build passes.
- [ ] python -m pytest -q passes in the backend environment.

## Evidence to record

- Browser and operating system:
- Test date:
- GLB file size:
- Imported mesh/object/material counts:
- Reported bounds:
- Export/import visual differences:
- Console errors or warnings:
- CI run URL:
- Remaining defects:
