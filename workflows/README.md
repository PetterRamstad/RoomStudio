# SwarmUI integration

RoomStudio calls the SwarmUI native HTTP API directly. You do not need to export or maintain a ComfyUI workflow for the first milestone.

## Configure

In the repository root, edit `.env.local`:

```env
SWARMUI_URL=http://127.0.0.1:7801
SWARMUI_MODEL=OfficialStableDiffusion/sd_xl_base_1.0
SWARMUI_TIMEOUT_SECONDS=600
INTERIOR_DATASET_ROOT=D:/your/path/to/interior-dataset
VITE_API_BASE_URL=http://127.0.0.1:8000
```

Keep SwarmUI running on your PC, then start RoomStudio's API and frontend with `.scripts/run.ps1`. Check `http://127.0.0.1:8000/api/status`.

## Replace selected furniture

1. Upload a room photo in RoomStudio.
2. Paint over the furniture you want to replace. The red overlay is the editable mask.
3. Leave walls, windows, floor, and other furniture unpainted.
4. Click **Replace marked furniture**. RoomStudio sends the original image and a black-and-white mask to SwarmUI's native generation API using the selected SDXL model.
5. Inspect the output. Inpainting aims to preserve unmasked pixels, but diffusion may still change details outside the mask. Refine the mask or lower image creativity if needed.

The first milestone uses manual masking. Automatic furniture detection and segmentation using Grounding DINO/SAM2 are not wired into the app yet. The dataset endpoint inventories images locally but does not train the model.

## Troubleshooting

- **Cannot connect**: check that SwarmUI is running at `http://127.0.0.1:7801`.
- **Model not found**: use the exact model identifier shown in SwarmUI. The expected SDXL identifier is `OfficialStableDiffusion/sd_xl_base_1.0`.
- **401/403**: if API authentication is enabled, set `SWARMUI_TOKEN` to the token value used by SwarmUI.
- **Slow generation**: increase `SWARMUI_TIMEOUT_SECONDS`; large resolutions and model loading can take time.

Do not expose SwarmUI's API publicly without an authenticated private tunnel.
