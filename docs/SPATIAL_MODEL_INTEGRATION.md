# Spatial model integration evaluation: InSpatio vs. Wan

**Decision:** keep SwarmUI + SDXL with Grounding DINO/SAM as RoomStudio's core furniture-replacement path. If adding one of these two projects as an optional experiment, evaluate **InSpatio-World 1.5 first** for spatial viewpoint exploration. Do not add Wan as the core replacement engine.

This is an architecture recommendation based on the documented tasks and interfaces, not a local performance benchmark. The user's machine, CUDA environment, checkpoints, and generation quality have not been tested from this branch.

## Fit against RoomStudio's actual goal

RoomStudio currently supports editable room layouts, a Three.js scene, SwarmUI image generation, and a manually painted mask for furniture inpainting. The next core improvement is automatic target selection and better preservation of unmasked parts of the source photograph. Neither InSpatio nor general Wan video generation replaces Grounding DINO detection, SAM segmentation, or a validated masked-inpainting process.

InSpatio is the better *optional spatial exploration* candidate because InSpatio-World 1.5 explicitly supports single-image, four-image, and video input to generate a viewpoint-conditioned scene video. Its public runner can also use supplied camera trajectories for video input. It requires model checkpoints and a separate Python/CUDA environment, so this remains a follow-up experiment, not a core dependency (InSpatio, n.d.-a).

Wan is the better fit only if the team explicitly wants to generate short, stylized image-to-video room walkthroughs. Wan2.1 supports image-to-video and includes a small 1.3B variant, but standard video generation does not guarantee camera geometry, furniture identity, or pixel-level preservation across frames (Wan Team, 2025).

## Option A: InSpatio-World 1.5, recommended for spatial view exploration

Official code: https://github.com/inspatio/inspatio-world-v1.5

The repository lists Python 3.10 and CUDA 12.6 requirements. Its documented inference inputs are a single image, four images, or a video. It downloads at least three model components: InSpatio-World 1.5 (1.3B), Wan2.1 T2V 1.3B components, and Depth Anything 3. Its outputs include source, render, mask, and prediction videos. The source is licensed Apache-2.0, but the repository explicitly warns that dependencies are independently licensed (InSpatio, n.d.-a).

**Proposed feature:** after a user is satisfied with a static generated/replaced room, offer an optional "Explore viewpoints" experiment. Treat the generated video as a visual preview only, not as a source of precise 3D measurements, furniture dimensions, or an editable mesh.

**Integration shape:**
1. Clone InSpatio into a separate experimental directory outside the RoomStudio repository.
2. Create its own conda/Python/CUDA environment and follow its current model instructions and licenses.
3. Download checkpoints only after confirming GPU memory, free disk space, and license terms.
4. Verify the official example runs independently of RoomStudio.
5. Prepare one test-room scene in the format expected by InSpatio, and measure VRAM, latency, viewpoint consistency, and preservation of furniture details.
6. Only after a passing smoke test, add an isolated worker that accepts a RoomStudio artifact ID, runs the model, and returns an output artifact ID. Avoid arbitrary filesystem paths from the browser.
7. Make this feature optional and keep the current API and SwarmUI generation operational if the worker is unavailable.

**Caveats:** documented CUDA/Python versions may not match the existing RoomStudio environment. A single photo cannot reveal unseen parts of the room with certainty, and generated novel views may hallucinate details. The model also has a multi-component checkpoint setup. Its availability on a website does not prove that its local repository, weights, and Python environment are already installed on the user's computer.

## Option B: Wan2.1/Wan2.2, not selected as the first integration

Official code: https://github.com/Wan-Video/Wan2.1 and https://github.com/Wan-Video/Wan2.2

Wan is an open video-generation family with text-to-video, image-to-video, and editing variants. The Wan2.1 documentation describes a T2V-1.3B variant requiring about 8.19 GB VRAM for the documented setup and shows an RTX 4090 generating a 5-second 480p video in about four minutes without optimizations. These are upstream reference figures, not guaranteed RoomStudio timings. Other variants have much higher hardware requirements (Wan Team, 2025).

**Possible feature:** create an optional animated presentation from a final room image. It is not recommended for the core "replace this real sofa and preserve the rest of the photograph" requirement because a video model is not a substitute for instance segmentation and controlled inpainting. Any animation should be checked for drifting furniture, changing object counts, or changing room geometry.

## What was applied on this branch

The branch includes a minimal, safe integration scaffold:

- `INSPATIO_WORLD_ROOT` and `INSPATIO_WORLD_PYTHON` in `.env.example`, so an experiment can point to an isolated local checkout and its dedicated Python executable.
- `GET /api/spatial/inspatio/status`, which checks the repository, expected source/config files, expected checkpoint paths, and Python executable path without importing heavy ML packages.
- Tests for the unconfigured and missing-repository states.
- README documentation clarifying that this is only a readiness check, not inference.

The API reports `integrationImplemented: false` on purpose. It does not execute the model, download weights, install CUDA packages, or change the existing SwarmUI route. InSpatio's own single-image scene preparation and end-to-end output still need a local smoke test before a generation endpoint or UI control can be implemented reliably.

## Local validation steps

1. Start RoomStudio normally, then query `GET /api/spatial/inspatio/status`.
2. Without configuration, expect `state: "not_configured"`.
3. Set `INSPATIO_WORLD_ROOT` and `INSPATIO_WORLD_PYTHON` in `.env.local` to the real checkout and its inference environment. Restart the API.
4. Review the endpoint's missing source files and checkpoint paths. A `ready_for_smoke_test` result only means the expected paths exist, not that the model can load or generate.
5. Run the official InSpatio example directly in its own environment before building a worker adapter.
6. Run the existing backend tests and frontend build to ensure core RoomStudio functionality remains unaffected.

## References

InSpatio. (n.d.-a). *InSpatio-World 1.5* [Computer software]. GitHub. https://github.com/inspatio/inspatio-world-v1.5

InSpatio. (n.d.-b). *WorldFM* [Computer software]. GitHub. https://github.com/inspatio/worldfm

InSpatio. (2026, March 4). *InSpatio-WorldFM: An open-source real-time generative frame model for spatial intelligence*. https://www.inspatio.com/models/worldfm

Wan Team. (2025). *Wan2.1: Open and advanced large-scale video generative models* [Computer software]. GitHub. https://github.com/Wan-Video/Wan2.1

Wan Team. (n.d.). *Wan2.2* [Computer software]. GitHub. https://github.com/Wan-Video/Wan2.2
