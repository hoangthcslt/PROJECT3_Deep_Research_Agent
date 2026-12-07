"""
Week 6 Experimental Evaluation Package (W6-1, W6-2, W6-4, W6-6).

Provides:
- Canonical 10-TC benchmark suite (`TC01`-`TC10`) matching `docs/spec/00_overview.md`
- Resumable benchmark runner with per-run checkpointing and golden-run capture
- Independent Claude LLM-as-a-Judge evaluator + blinded human calibration (Cohen's Kappa)
- Statistical aggregation (mean, std, p50, p95) for NFR and ablation tables
"""
