# Meta DINOv3 + dino.txt setup for RoomStudio

RoomStudio's active vision pipeline uses Meta's official DINOv3 ViT-L/16 backbone
with the released dino.txt text-alignment head. Grounding DINO and SAM2 are no
longer loaded by the application.

The model produces text-aligned patch cosine similarities. RoomStudio groups connected
high-scoring patches into selectable furniture candidates, derives bounding
boxes, and converts the selected region into a full-resolution proposal mask.
Because the native patch grid is lower resolution than the room photograph,
the existing manual mask editor remains important for correcting edges before
replacement. Candidate match scores are derived from patch cosine similarity;
they are not calibrated probabilities.

## 1. Accept Meta's terms and obtain the weights

1. Read and accept Meta's DINOv3 license:
   https://github.com/facebookresearch/dinov3/blob/main/LICENSE.md
2. Follow the official DINOv3 README's pretrained-model access process:
   https://github.com/facebookresearch/dinov3
3. Obtain the ViT-L/16 backbone checkpoint, the dino.txt vision-head/text-encoder
   checkpoint, and the BPE vocabulary. Review and comply with any separate vocabulary license terms as well.
4. Do not commit model weights, vocabulary files, access links, or credentials to
   this repository. Store them outside Git.

The official dino.txt hub entry is
`dinov3_vitl16_dinotxt_tet1280d20h24l`. It uses a ViT-L/16 backbone.

## 2. Clone the official implementation

Run in WSL from the RoomStudio repository root:

```bash
mkdir -p models
git clone https://github.com/facebookresearch/dinov3.git models/dinov3
```

RoomStudio uses the official PyTorch Hub entry point and the optional runtime
dependencies below. It does not need the full DINOv3 training environment.

## 3. Install the vision runtime

First install a CUDA-enabled PyTorch build that matches the installed NVIDIA
driver. Use https://pytorch.org/get-started/locally/. Then install:

```bash
python -m pip install -r backend/requirements-vision.txt
```

Meta's repository documents PyTorch 2.7.1 or newer for its training/evaluation
environment. The application uses the inference hub entry point; the exact
supported local PyTorch/CUDA combination must be confirmed on the target
machine.

## 4. Configure local model paths

Set these variables in `.env.local` using paths that exist in your WSL
environment. Windows paths are supported by RoomStudio's local path resolver.

```env
DINOV3_REPO_PATH=/path/to/RoomStudio/models/dinov3
DINOV3_BACKBONE_WEIGHTS=/path/to/dinov3_vitl16_pretrain_lvd1689m.pth
DINOV3_DINOTXT_WEIGHTS=/path/to/dinov3_vitl16_dinotxt_vision_head_and_text_encoder.pth
DINOV3_BPE_PATH=/path/to/bpe_simple_vocab_16e6.txt.gz
ROOMSTUDIO_VISION_DEVICE=auto
DINOV3_MASK_THRESHOLD=0.25
```

Use the actual downloaded filenames. The values above are examples, not
pre-populated or verified paths. Never put private download URLs or tokens in
Git.

## 5. Check readiness and run inference

Restart the RoomStudio API, then run:

```bash
python scripts/diagnose_vision.py
```

Check `GET /api/vision/status`. It should report
`ready_for_smoke_test` once all files and packages are available. This is a
configuration check, not proof of successful inference.

Run inference against a furniture photograph:

```bash
python scripts/smoke_test_vision.py /path/to/room.jpg --prompt "sofa ."
```

The script saves detection overlays, the proposed mask, and the transparent
cutout for visual review. Inspect the mask and correct it in the RoomStudio
mask editor before replacing furniture.

## 6. Hardware notes

The target machine has an NVIDIA RTX 4070 with 12 GB VRAM and 32 GB RAM.
ViT-L/16 is substantially smaller than ViT-7B, but actual peak memory depends
on image dimensions, precision, CUDA/PyTorch versions, and other resident GPU
workloads. RoomStudio loads the model lazily and uses CUDA autocast when
available. If VRAM is insufficient, close other GPU-heavy workloads before
inference.

## 7. API compatibility

The existing `/api/vision/detect` and `/api/vision/segment` endpoints keep
their response shape so room-object persistence, the mask editor, asset
persistence, and furniture replacement continue to use the same workflow.
Segmentation uses the persisted object's label as its text prompt. Requests
without a persisted object can provide the optional `label` field.

The old Grounding DINO and SAM2 environment variables are no longer read by
the active vision service. Existing room objects, saved masks, cutouts, and
design versions remain stored as before.

## References

- Meta AI. (2025). *DINOv3: Reference PyTorch implementation and models*.
  https://github.com/facebookresearch/dinov3
- Meta AI. (2025). *DINOv3 license*.
  https://github.com/facebookresearch/dinov3/blob/main/LICENSE.md
