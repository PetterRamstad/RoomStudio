# Spatial model integration evaluation: InSpatio vs. Wan

**Status:** research and integration scaffold. No large model weights or third-party dependencies are installed by RoomStudio.

## Recommendation

Prioritize **InSpatio-World as an optional spatial visualization experiment**. Keep the current SwarmUI + SDXL path as the default. Do not integrate Wan as the first implementation.

RoomStudio currently performs single-image room generation and mask-guided furniture replacement using SwarmUI, alongside a Three.js layout editor. It does not currently produce temporally consistent scene exploration. InSpatio-World is designed to infer novel views from an image, image set, panorama, or video, so it is more directly aligned with a later "explore this room from another viewpoint" capability. Wan is a strong open video-generation family, but general cinematic motion generation does not itself provide the spatial constraints, room geometry, or object-level preservation required for reliable furniture replacement.

This recommendation is an architecture fit assessment, not a quality benchmark. Actual results depend on model version, GPU, drivers, dependency compatibility, and inference settings.

## What each option can contribute

### InSpatio

Public projects include [InSpatio-World](https://github.com/inspatio/inspatio-world), [InSpatio-World 1.5](https://github.com/inspatio/inspatio-world-v1.5), and [WorldFM](https://github.com/inspatio/worldfm). InSpatio-World describes a pipeline for producing consistent novel views from one or more images or a video and includes depth estimation/captioning steps. The public setup documents Python/CUDA and large model checkpoint requirements.

**Potential RoomStudio use:** an opt-in “Explore viewpoint” experiment that takes an approved generated room image and creates a short spatial view sequence or novel-view result. It should not be treated as the segmentation system or as an object-accurate furniture replacement engine.

**Constraints:** this would be a separate Python/CUDA inference environment or worker, not something to install into the existing lightweight FastAPI environment. Its own repository and checkpoint licenses must be followed individually. Keep it out of the default setup until a GPU smoke test proves it fits the user's hardware and desired latency.

### Wan

Official repositories: [Wan2.1](https://github.com/Wan-Video/Wan2.1) and [Wan2.2](https://github.com/Wan-Video/Wan2.2). Wan supports text-to-video and image-to-video generation. Wan2.2's 5B text-image-to-video model is described as running at 720p with offloading options on consumer cards such as an RTX 4090, while the 14B image-to-video example calls for at least 80 GB VRAM. Exact memory depends on configuration and optimizations.

**Potential RoomStudio use:** generate a short stylistic walkthrough or animated presentation from a final room image. This would be a presentation feature, not the core furniture replacement step.

**Why not first:** video generation may introduce drift in furniture shape, room geometry, object count, and material details across frames. RoomStudio needs reliable object selection, mask refinement, and image preservation first. Wan can be reconsidered if animated walkthroughs become a product requirement.

## Suggested staged architecture

1. Keep current SwarmUI/SDXL flow for static generation and inpainting.
2. Add Grounding DINO + SAM2 object selection and reviewed masks for real furniture replacement, with lazy loading and per-model compatibility checks.
3. Add an optional isolated spatial worker for InSpatio-World. Treat output as a preview, not authoritative 3D geometry.
4. Only add Wan in a separate optional worker if animation is explicitly desired.
5. Evaluate with fixed room-photo test cases and report: object/architecture preservation, temporal or view consistency where relevant, VRAM peak, latency, and failures. Never assume generative output preserved all unmasked pixels without measuring it.

## Proposed worker contract

Keep the interface independent of a particular model version:

- Input: a locally stored image reference, optional prompt, task enum, and validated settings.
- Output: status, model/version, artifact path(s), elapsed time, and structured diagnostics.
- Never pass arbitrary user-provided filesystem paths into a worker.
- Do not load model weights at FastAPI import time.
- Do not download weights as part of ordinary app setup or CI.
- Make unavailable models report "not configured" rather than breaking existing SwarmUI generation.
- Keep image and video artifacts, model weights, caches, and environment files out of Git.
- Run heavyweight models in isolated environments or a separate process to avoid conflicting Torch/CUDA dependencies.

## Local evaluation checklist

- [ ] Check `nvidia-smi`, driver/CUDA and available VRAM.
- [ ] Clone the official model repository into a separate experiments directory, not inside RoomStudio's production Python environment.
- [ ] Read the current model README, license file, and checkpoint model card.
- [ ] Download checkpoints explicitly only after confirming storage and license.
- [ ] Run one official example outside RoomStudio.
- [ ] Measure peak VRAM and generation latency with SDXL idle and active.
- [ ] Try 3 to 5 RoomStudio sample rooms and visually compare output.
- [ ] Verify no generated weights, source room images, or outputs were added to Git.
- [ ] Only then implement a worker adapter and feature flag.

## Current implementation scope

This branch adds research and a safe integration proposal only. It intentionally does **not**:
- install or download models or checkpoints;
- add CUDA/PyTorch dependencies to the backend requirements;
- claim either model works on this machine;
- change the default SwarmUI generation flow;
- expose new API endpoints that cannot yet return valid outputs.

## Sources

- InSpatio. (n.d.). *InSpatio-World*. GitHub. https://github.com/inspatio/inspatio-world
- InSpatio. (n.d.). *InSpatio-World 1.5*. GitHub. https://github.com/inspatio/inspatio-world-v1.5
- InSpatio. (n.d.). *Open source models*. https://www.inspatio.com/models
- Wan Team. (2025). *Wan: Open and advanced large-scale video generative models* [Software]. GitHub. https://github.com/Wan-Video/Wan2.1
- Wan Team. (n.d.). *Wan2.2*. GitHub. https://github.com/Wan-Video/Wan2.2
