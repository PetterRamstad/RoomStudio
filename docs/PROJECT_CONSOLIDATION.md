# ACIT4040 Project Consolidation

## Target

RoomStudio is the only application and canonical repository. The work from
ACIT4040-TestRepo and ACIT4040-TestRepo-V2 is selectively consolidated here.
The source repositories remain unchanged as historical references.

## What was brought into RoomStudio

### From ACIT4040-TestRepo-V2

- SigLIP2 image embedding adapter with lazy optional imports and explicit
  CPU/CUDA selection.
- Qdrant object vector index with deterministic point IDs, category filtering,
  object exclusions and model/dimension metadata.
- Preference-profile aggregation, visual retrieval-aware ranking, deterministic
  exploration and diversity selection.
- Optional dependency group isolated in backend/requirements-ai.txt.

### From ACIT4040-TestRepo

- Small, deterministic preference-learning primitives.
- Reproducible ranking and stable tie-breaking.
- Diversity-aware candidate selection.
- A modular, dependency-light design that can be called by RoomStudio's
  existing recommender rather than introducing a second API application.

## Integration boundaries

- Existing RoomStudio routes, database, room store, frontend, vision service,
  SwarmUI workflow and GLB tooling remain authoritative.
- No second FastAPI app, SQLAlchemy database, auth system or frontend was copied.
- SigLIP2 and Qdrant are optional. Importing the base application must not
  download weights, initialize a GPU, or require a Qdrant service.
- The existing metadata recommender remains the fallback and baseline.
- Vector index creation is an explicit offline operation. No destructive
  collection recreation is performed automatically.
- User feedback remains under RoomStudio's existing persistence and API
  contracts. A later integration step should connect these pure services to
  the existing product-feedback route after a local database/API regression run.

## Current implementation status

The integration branch adds reusable backend services and focused unit tests.
It does not yet automatically extract and index all RoomStudio room objects,
nor does it replace the current recommendation endpoint. Those steps require
wiring object artifact persistence to the current RoomStudio vision and
RoomStore contracts, then validating against a real local Qdrant instance.

## Optional setup

From the repository root:

```powershell
python -m pip install -r backend/requirements-ai.txt
```

For SigLIP2, the first explicit model initialization downloads model weights
from Hugging Face unless the model is already cached. Qdrant must be running
locally or ROOMSTUDIO_QDRANT_URL must point to an available instance.

## Validation

```powershell
python -m pytest tests/test_semantic_retrieval.py tests/test_preference_learning.py -q
```

Run the complete existing test suite after these focused tests:

```powershell
python -m pytest -q
npm run build
```

GPU inference, Qdrant persistence, real room-object extraction and frontend
end-to-end behavior must be smoke-tested on the target Windows/WSL machine.
