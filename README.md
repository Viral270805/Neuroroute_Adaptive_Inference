# NeuroRoute: Self-Optimizing AI Inference Architecture

> **SNH-AI-02** — An adaptive AI system that selects a cost-aware computational route for every task.

NeuroRoute estimates the complexity and risk of an input, builds an appropriate model and tool graph, executes only the required components, measures confidence, and escalates uncertain or high-impact outputs to an independent verifier.

## Challenge coverage

| Challenge requirement | NeuroRoute implementation |
| --- | --- |
| At least 3 components/models | Fast response, retrieval, deterministic tool, vision signal extractor, reasoner, and independent verifier |
| Dynamic routing | Complexity, risk, and input modality select a different route for every task |
| Retrieval, vision, and tools | Local retrieval, image-input routing, and a safe calculator tool |
| Confidence and escalation | Confidence gate adds independent verification for low-confidence or high-risk tasks |
| Cost and latency tracking | Per-component and full-route estimates appear in the dashboard and API |
| Fixed-pipeline comparison | Six-task benchmark compares NeuroRoute with an all-components fixed baseline |

## Architecture

```text
Input → Complexity Estimator → Route Graph Generation → Execution → Confidence Check → Escalation / Termination
```

The dashboard exposes the generated graph, selected components, route explanation, confidence, cost, latency, final response, and benchmark comparison.

## Run locally

Requirements: Python 3.11 or later.

```bat
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 5174 --reload
```

Open `http://127.0.0.1:5174`. API documentation is available at `http://127.0.0.1:5174/docs`.

## Free local image analysis

The dashboard accepts PNG, JPEG, WEBP, and GIF uploads up to 8 MB. The default vision pipeline runs locally without an API key, billing account, or network connection. It validates and decodes an uploaded image, reports dimensions, exposure, contrast, edge detail, and dominant tones, then injects that evidence into the adaptive route. Uploaded images are not saved by the application.

The included local visual-reference catalog contains labelled industrial images. For a high-similarity known reference, the system can return a category match. For unknown images, it reports local diagnostics only. This is a curated visual-reference matcher, not a general object-recognition model.

To rebuild the catalog after adding labelled images, run:

```bat
python scripts\index_reference_catalog.py
```

To download the public reference catalog again, run:

```bat
python scripts\download_wikimedia_reference_catalog.py
```

## Demo sequence

1. **Quick math** selects the fast response component and precision tool.
2. **RAG policy** selects local retrieval and the reasoning component.
3. **Vision inspection** selects local visual diagnostics, reasoning, and confidence-driven verification.
4. **High-risk escalation** invokes the independent verifier even when the task is short.
5. The evaluation section compares the adaptive route with an always-on fixed pipeline.

## Verification

```bat
python -m pytest -q
python scripts\run_evaluation.py
```

Expected: ten passing tests and lower estimated latency and cost than the fixed route in the deterministic benchmark.

## Repository and image licences

The source code is licensed under the MIT License. The visual-reference images have their own licences and are not covered by the code licence. Each included public image has source, creator, and licence metadata in `data/reference_catalog/images/industrial_machinery/sources.json`. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for the image-corpus notice.

## Production extension path

Replace the deterministic adapters with live model clients, swap local retrieval for FAISS, Chroma, Pinecone, or pgvector, attach observability traces, and persist routing decisions to a database. The API and frontend contracts are structured to support these integrations.
"# Neuroroute_Adaptive_Inference" 
