# Test fixtures

Sample PDFs, recorded API responses, and golden runs (TC01, TC02, TC10). No secrets or personal data.

## Benchmark PDFs (`W6-1`)
- `tc07_rag_draft.pdf`: Draft research preprint (*Adaptive Hybrid-Graph RAG*) used for `TC07` (PDF ingestion + SOTA novelty validation). Regenerate with `python scripts/generate_benchmark_pdfs.py`.
- `tc09_hardware_datasheet.pdf`: Hardware technical datasheet (*NovaCore X200 AI Accelerator*, 3 structured benchmark tables) used for `TC09` (PDF table extraction + Nvidia H100 comparison).
- `golden_runs/`: Recorded live runs for `TC01`, `TC02`, `TC10` (`W4-9` / `W6-1` / `W7-4` offline demo replay).
