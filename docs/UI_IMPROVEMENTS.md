# UI improvements, December 2026

Scope: frontend only. The Python backend and its API are unchanged.

## What was wrong and what changed

| Problem found | Change |
|---|---|
| The replacement request named the piece selected in the Planner, not the one marked in the photo | The editor asks what is being replaced and how, in its own fields |
| Rugs were 72 cm high blocks that hid the coffee table, and all furniture was boxes | Each kind of furniture has its own 3D shape and floor plan symbol |
| A reload lost the layout, and exported files could not be opened again | Autosave in the browser, undo/redo, and opening of layout files, including files from version 0.3 |
| Clearing a number field snapped it to the minimum | Fields apply on Enter or when left, and accept `4,5` as well as `4.5` |
| The mask was painted on a thumbnail in the sidebar | The photo fills the workspace |
| Object list and properties sat below an experimental panel | Room, furniture and properties sit beside the view. GLB tools moved to **Files** |
| On a phone, a long form came before the room | The room comes first |
| Text down to 8 px, low contrast | Smallest text is 12.4 px, contrast at least 4.5:1 |
| "roomlab" name, a project card and a profile button that did nothing | Removed |
| The 3D view redrew constantly | It redraws only when something changes |

## Measurements

Measured in Chromium at 1440 x 900 with a script that reads computed styles. It covers HTML text and controls, not text inside the floor plan drawing or images. It is not a full accessibility audit.

| | Planner before | Planner after | Editor before | Editor after |
|---|---|---|---|---|
| Texts under 12 px | 65 of 76 | 0 of 59 | 64 of 75 | 0 of 56 |
| Texts under the WCAG AA contrast minimum | 47 | 0 | 26 | 0 |
| Controls smaller than 24 x 24 px | 6 | 0 | 5 | 0 |

## Not done

- Reopening a room saved on the server. `GET /api/rooms` exists, but no screen uses it.
- `RoomStudioWorkflow.tsx` is reorganised on screen but is still one large component.
- Doors, windows and saved mask areas in the layout.
- No real SwarmUI, DINOv3 or InSpatio run was part of this work. Use the smoke test checklist before a release.

## Reference

Campbell, A., Adams, C., Montgomery, R. B., Cooper, M., & Kirkpatrick, A. (Eds.). (2024). *Web Content Accessibility Guidelines (WCAG) 2.2*. World Wide Web Consortium. https://www.w3.org/TR/WCAG22/
