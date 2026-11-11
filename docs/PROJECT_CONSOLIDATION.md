# ACIT4040 Project Consolidation

## Target architecture

RoomStudio is the only application and canonical repository. Work from
ACIT4040-TestRepo and ACIT4040-TestRepo-V2 is selectively consolidated here.
The source repositories remain unchanged as historical references.

The approved architecture keeps the existing RoomStudio API, SQLite store,
filesystem artifact store, frontend and workflow as the system of record.
SigLIP2 and Qdrant are optional capabilities. A clean base installation must
not require their packages, model weights, GPU or service.

## Phase 0: foundation stabilization

The initial consolidation commit is retained in Git history. Its reusable
preference and semantic-retrieval modules are experimental building blocks,
not yet connected to the production recommendation or object-processing APIs.

The Qdrant adapter now normalizes object metadata to a canonical `category`
payload field. It accepts either `category` or the legacy `label` key at
write time, and keeps a display `label`. This avoids the source projects'
metadata-key mismatch.

The existing RoomStudio metadata recommender and persisted feedback remain
authoritative. Do not create a second preference profile or replace its
ranking behavior until a measured integration demonstrates an improvement.
The standalone preference-learning module is retained as an isolated
experiment and test target, not as a second persisted preference system.

## Phase 1: unified object persistence

RoomStudio's existing `RoomStore` now owns a `room_objects` table. The
record links an extracted object to its room and managed assets without
storing image bytes or vectors in SQLite.

The persisted object contract contains:

- Stable UUID object ID and owning room ID.
- Optional source, segmentation-mask and cutout asset IDs. Every linked asset
  must belong to the same room.
- Human-readable label, normalized category and optional confidence.
- Bounding box with explicit `pixels` or `normalized` coordinate space.
- JSON attributes for source-specific metadata.
- Embedding status (`pending`, `ready`, `failed`, `skipped`) and optional
  model, model revision and vector dimension metadata.
- Pipeline version and creation/update timestamps.

The schema is created additively with `CREATE TABLE IF NOT EXISTS`, so
existing room databases are not rebuilt or deleted. Room reads now include
their associated objects. Dedicated create, get, list and update methods
validate metadata and room ownership. The existing room API now exposes
`POST/GET /api/rooms/{room_id}/objects`,
`GET /api/rooms/{room_id}/objects/{object_id}`, and
`PATCH /api/rooms/{room_id}/objects/{object_id}`. The existing
`GET /api/rooms/{room_id}` response also includes an `objects` array.

Vectors remain in the optional vector index, while masks and cutouts remain
in RoomStudio's existing artifact store. SQLite stores only asset references
and descriptive metadata.

## What was brought into RoomStudio

### From ACIT4040-TestRepo-V2

- SigLIP2 image embedding adapter with lazy optional imports and explicit
  CPU/CUDA selection.
- Qdrant object vector index with deterministic point IDs and canonical
  category metadata.
- Preference-profile aggregation, visual retrieval-aware ranking, deterministic
  exploration and diversity selection, retained as isolated experimental
  primitives pending evaluation.

### From ACIT4040-TestRepo

- Small, deterministic preference-learning primitives.
- Reproducible ranking and stable tie-breaking.
- Diversity-aware candidate selection.
- Modular, dependency-light design without copying a second application.

## Integration boundaries

- Existing RoomStudio routes, database, room store, frontend, vision service,
  SwarmUI workflow and GLB tooling remain authoritative.
- No second FastAPI app, SQLAlchemy database, auth system or frontend was copied.
- SigLIP2 and Qdrant are optional. Importing the base application does not
  download weights, initialize a GPU or require a Qdrant service.
- Room object metadata and asset references are persisted in RoomStudio.
  Embedding vectors and image bytes are not stored in SQLite.
- Object extraction, review UX, background embedding jobs, Qdrant indexing and
  semantic recommendation are not yet wired end to end.
- No source repository has been modified or deleted.

## Optional setup

From the repository root:

```powershell
python -m pip install -r backend/requirements-ai.txt
```

For SigLIP2, the first explicit model initialization downloads model weights
from Hugging Face unless the model is already cached. Qdrant must be running
locally or ROOMSTUDIO_QDRANT_URL must point to an available instance.

## Validation

Focused local tests:

```powershell
python -m pytest tests/test_room_store.py tests/test_room_objects.py tests/test_semantic_retrieval.py tests/test_preference_learning.py -q
```

Full regression checks:

```powershell
python -m pytest -q
npm run build
```

Repository-side edits and static inspection are not equivalent to executing
these commands. The tests above, Windows/WSL GPU inference, Qdrant persistence,
and the full vision-to-object workflow still require execution in the local
development environment before Phase 0 and Phase 1 can be considered fully
validated.
