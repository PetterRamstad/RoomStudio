# RoomStudio manual regression smoke test

Run this checklist after frontend, API, mask-editor or inference changes. It does not require GPU tests in ordinary CI, but the real furniture-replacement path must be checked locally before a release.

## 1. Start-up and configuration

- [ ] From a clean checkout, run `npm ci`, install `backend/requirements.txt`, then start the frontend and backend using the current README commands.
- [ ] Keep the API in `ROOMSTUDIO_DEPLOYMENT_MODE=local` while bound to localhost.
- [ ] Confirm SwarmUI responds at the configured local address, usually `http://127.0.0.1:7801`.
- [ ] Confirm the frontend clearly reports when the API is disconnected rather than implying that the GPU is connected.
- [ ] Set remote mode only when intentionally using a remotely reachable service. Confirm it refuses startup if the bearer token or explicit non-wildcard CORS origins are missing.

## 2. Room planning workspace

- [ ] Switch between Planner and Furniture editor and back. Room dimensions, furniture positions, source photo, mask, generated result and recommendation state should be preserved.
- [ ] Change 3D objects, dimensions, colors and floor-plan positions repeatedly. Check the scene stays interactive and no console error appears.
- [ ] Reload the page and confirm the layout is restored. Undo and redo a drag, a rotation and a removal.
- [ ] On a real phone, drag furniture in both views and paint a mask with a finger.
- [ ] Confirm the floor-plan workspace remains usable if WebGL initialization fails or is unavailable.

## 3. Photo-based furniture replacement

- [ ] Upload a PNG, JPG or WebP room photo and verify it remains available as the unchanged source.
- [ ] Paint a mask over exactly one furniture item at the default zoom, then repeat at 200% or higher using Pan as a separate interaction mode.
- [ ] Verify the brush cursor follows the pointer and matches brush diameter; change overlay opacity.
- [ ] Paint multiple strokes, Undo, Redo, then create a new stroke after Undo and confirm the redo history clears. Clear the mask and confirm generation requires a new mask.
- [ ] Upload a different image and verify mask history and mask selection reset for the new source only.
- [ ] Generate a replacement with the actual local SwarmUI path. Check target color, furniture boundaries, shadows and unmasked areas by visual review and the before/after slider.
- [ ] Verify a failed generation leaves the source photo, mask, product choice and prompt available to retry. Confirm a new output does not overwrite an earlier saved version.
- [ ] Use image preview by keyboard: open a preview, Tab and Shift+Tab within the dialog, press Escape, and check focus returns to the invoking control.

## 4. InSpatio job recovery

- [ ] Start an orbit or zoom job with a configured worker and wait for a result.
- [ ] Stop browser polling and verify the UI explains that the backend job may continue.
- [ ] Resume polling with the retained job ID. Simulate a temporary network failure if practical and verify bounded retries.
- [ ] Confirm the UI does not invent progress percentages and does not mark a still-running backend job failed solely because the browser stopped waiting.

## 5. API security and limits

- [ ] In local mode, confirm a loopback request succeeds and a request from another network address receives a local-only 403.
- [ ] When `ROOMSTUDIO_API_TOKEN` is set, confirm missing and wrong tokens are rejected for API routes and asset downloads; a correct bearer token succeeds.
- [ ] Test remote-mode startup with missing token, missing CORS origins and wildcard CORS, then with valid settings.
- [ ] Confirm oversized Content-Length requests and oversized image data URLs receive an actionable 413 response.

## 6. Automated checks and image diagnostics

```bash
npm ci
npm run build
python -m pip install -r backend/requirements.txt
python -m pytest -q
python scripts/evaluate_inpainting_quality.py source.jpg mask.png generated.png --target-color "#006400" --json-out outputs/evaluation/run.json
```

Use the same source, mask, model, prompt, seed and output-size policy for repeated evaluations. Metrics are diagnostic signals only, so visually inspect representative outputs as well.
