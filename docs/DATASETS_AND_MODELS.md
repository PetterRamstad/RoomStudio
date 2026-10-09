# Dataset and model strategy

## Reuse the local interior dataset first

The project should reference the dataset already stored on the developer's PC using `INTERIOR_DATASET_ROOT`. The setup scripts cannot discover an arbitrary path on a remote PC, so configure it once in `.env.local`. The API's dataset status endpoint reports the directory and image counts. Dataset files are not copied into Git.

Recommended folder structure:
- bathroom/
- bedroom/
- childrens_room/
- dining_room/
- hallway_entrance/
- home_office/
- kitchen/
- living_room/
- mixed/
- other_interior/

## Do we need to download another image dataset?

Not for the first inference demo. Pretrained models can run without training on another dataset. Add public data only when a defined task requires it:
- retrieval and preference learning: consistent, licensed interior images with useful labels/metadata;
- segmentation evaluation: images with object masks and a compatible license;
- 3D scene construction: actual licensed GLB/GLTF furniture assets, not only photographs;
- training/fine-tuning: carefully split data, deduplicated and labeled for the target task.

Do not mix dataset training and test splits. Keep provenance and license information in a manifest. Avoid downloading a huge dataset merely to populate the UI.

## Model reuse before installation

Run `python scripts/model_manager.py inventory`. Review paths and package versions. Then check:
- model family and architecture;
- checkpoint format and precision;
- required configuration file;
- code/version compatibility;
- VRAM needs;
- model and dataset license.

A version mismatch can be usable, but the inventory alone cannot prove it. Validate with a small inference smoke test before making a duplicate download.

## Suggested order

1. Existing LLM + existing image-generation checkpoint.
2. Grounding DINO for text-prompted object localization, if not already usable.
3. SAM 2.1 for segmentation, if not already usable.
4. One inpainting/editing model compatible with current GPU and UI.
5. A small, licensed GLB furniture library for actual 3D assets.
6. A public dataset only when a specific training/evaluation requirement is identified.
