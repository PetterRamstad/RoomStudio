# Grounding DINO and SAM2 setup (superseded)

The active RoomStudio vision implementation has been migrated to Meta DINOv3
ViT-L/16 with dino.txt. Grounding DINO and SAM2 are no longer loaded by the
application.

See the current instructions in [DINOv3 setup](DINOV3_SETUP.md), including
Meta's license, model weight files, local environment variables, and smoke
test commands.

Existing room objects, saved masks, cutouts, and design versions remain
compatible with the persisted RoomStudio workflow.
