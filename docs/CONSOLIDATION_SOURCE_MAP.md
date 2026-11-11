# Consolidation Source Map

This file records the origin of the consolidated ideas.

| RoomStudio addition | Source project | Source implementation |
|---|---|---|
| SigLIP2 encoder and lazy model loading | ACIT4040-TestRepo-V2 | backend/app/retrieval/encoder.py |
| Deterministic Qdrant object IDs and vector search | ACIT4040-TestRepo-V2 | backend/app/objects/embedding_service.py; backend/app/retrieval/qdrant_store.py |
| Object similarity metadata and category filtering | ACIT4040-TestRepo-V2 | backend/app/retrieval/object_similarity.py |
| Weighted preference profile and visual ranking | ACIT4040-TestRepo-V2 | backend/app/services/preference.py; backend/app/services/ranking.py |
| Diversity and exploration strategy | ACIT4040-TestRepo-V2 | backend/app/services/diversity.py; backend/app/agents/preference_agent.py |
| Deterministic, dependency-light preference primitives | ACIT4040-TestRepo | packages/preference/engine.py; packages/preference/candidate_selection.py |
| Modular separation and reproducible selection | ACIT4040-TestRepo | packages/retrieval; packages/preference |

The original repositories are not modified by this consolidation.
Implementations were adapted to RoomStudio's existing backend layout rather
than copied wholesale, to avoid introducing duplicate API servers, databases,
frontend applications or model initialization paths.
