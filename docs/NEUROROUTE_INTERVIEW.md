# NeuroRoute — interview talking points

- **What makes the route dynamic?** The estimator derives task complexity, risk, and modality needs from the request. Those signals construct a graph at run time rather than choosing one pre-written pipeline.
- **Why not let an LLM make every routing decision?** The routing policy is deterministic, fast, testable, and cost predictable. Model calls belong in the execution nodes; the orchestration layer remains observable and safe.
- **How does RAG work?** The prototype tokenizes the local knowledge base, computes cosine similarity, returns attributed chunks, and sends those chunks to the reasoning node. The retriever interface can be swapped for Chroma, FAISS, or Pinecone.
- **How does escalation work?** A pre-check confidence score is compared with a risk-aware threshold. Any low-confidence or high-risk run appends an Independent Verifier node and records why escalation happened.
- **How would you evaluate it?** Maintain a labelled routing suite with task type, expected tool/component set, final-answer quality score, latency, cost, confidence calibration, and escalation recall. Compare every release with a fixed baseline.
- **What is the honest boundary?** Component results and metrics are deterministic prototype adapters so the hackathon demo is repeatable. Production would replace adapters with model clients and collect real trace telemetry.
