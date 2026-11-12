# Local vision and InSpatio setup

RoomStudio supports local Grounding DINO and SAM2 Transformers snapshots without
downloading native `groundingdino` or `segment-anything-2` packages. The backend
loads models lazily and reuses them for subsequent requests.

## Vision requirements

- Python 3.11 in the repository `.venv`
- PyTorch with CUDA support
- `transformers==5.19.0`
- `huggingface_hub>=1.31.0,<3.0`
- NVIDIA GPU with enough VRAM for the selected snapshots; an RTX 4070 12 GB
  has been validated for sequential DINO then SAM2 inference

Set either explicit snapshot directories or rely on the standard Hugging Face
cache:

```env
GROUNDING_DINO_MODEL_PATH=C:/Users/<user>/.cache/huggingface/hub/models--IDEA-Research--grounding-dino-tiny/snapshots/<revision>
SAM2_MODEL_PATH=C:/Users/<user>/.cache/huggingface/hub/models--facebook--sam2.1-hiera-small/snapshots/<revision>
ROOMSTUDIO_VISION_DEVICE=auto
```

Windows Python also accepts WSL `/mnt/<drive>/...` values and resolves them to
Windows paths. Run the non-secret diagnostic from the repository root:

```powershell
.\.venv\Scripts\python.exe scripts\diagnose_vision.py
```

This reports the interpreter, versions, CUDA/GPU, selected device, resolved
model paths, and required-file readability. It never prints environment values
or tokens.

## Real DINO -> SAM2 smoke test

Start the API with `.\scripts\run.ps1`, then run:

```powershell
.\.venv\Scripts\python.exe scripts\smoke_test_vision.py "D:\path\to\room.jpg" --prompt "chair ."
```

The script requires a saved room image and authenticated API access when the
backend is protected. It saves `summary.json`, `detections.png`, the binary
mask, `segmentation-overlay.png`, and an optional transparent cutout under
`outputs\vision-smoke-test`. A configured status alone is not an inference
success.

## InSpatio

InSpatio must remain in its own checkout and Python environment. Required files
are:

- `run_scene_inference.py`
- `pipeline/depth_estimation.py`
- `configs/inference_1.3b.yaml`
- the 1.3B, Wan, and depth checkpoint paths
- a scene template containing `scene.json` and `input/view_00.png`

Configure:

```env
INSPATIO_WORLD_ROOT=C:/path/to/inspatio-world-v1.5
INSPATIO_WORLD_PYTHON=/home/<user>/miniforge3/envs/inspatio_world_test/bin/python
INSPATIO_SCENE_TEMPLATE=C:/path/to/inspatio-world-v1.5/examples/image_example_00
```

The worker understands WSL `/home/...` interpreters and invokes them through
`wsl.exe`, converting Windows file arguments to `/mnt/<drive>/...`. Verify that
the configured WSL distribution can actually execute the interpreter:

```powershell
wsl.exe -d Ubuntu -- /home/<user>/miniforge3/envs/inspatio_world_test/bin/python --version
```

If WSL returns `E_UNEXPECTED`, the API correctly reports `pythonExists: false`
and InSpatio remains blocked; repair the WSL distribution before running
`scripts\smoke_test_inspatio.py`. Do not create placeholder checkpoints or
scene files.
