# Semantic Belief Map Partition

Code and paper sources for the manuscript

> **Where the Peaks Are: Open-Vocabulary Semantic Belief Map Driven Region
> Partition for Heterogeneous Aerial-Ground Teams in Confined Spaces**
> (submitted to **IEEE Transactions on Automation Science and Engineering, T-ASE**)

This repository contains the partition simulation campaign, the sigma
calibration pipeline, the LOSO / failure-case analysis, and the LaTeX source of
the manuscript.

> **Data is NOT included.** The HSSD-Hab scene assets are governed by their own
> license; only the derived per-scene semantic tables and the pre-computed
> results shipped in `results/` are provided. See `code/data_prep/` for the
> download / build scripts. No model checkpoints are shipped.

## Relationship to the other repositories

| Repo | Paper | Scope |
|---|---|---|
| `nc-cvag` | Paper A (IEEE TIM) | Uncertainty-gated cross-view aerial-ground association |
| `air-ground-occlusion-taxonomy` | Paper Alpha (IEEE RA-L) | Occlusion taxonomy for aerial-ground teams |
| `air-ground-height-layer-lock` | Paper 1 (IEEE JSTARS) | Height-layer lock / structural cracks |
| **`semantic-belief-partition`** (this one) | **Paper B (IEEE T-ASE)** | **Open-vocabulary semantic belief map driven region partition** |

## Repository structure

```
semantic-belief-partition/
├── code/
│   ├── sim/             # partition simulation campaign (run_campaign.py, comm_sim.py, ...)
│   ├── calibration/     # sigma calibration: extract / fit / plot
│   ├── data_prep/       # HSSD semantic table builders + V2U4Real category map
│   ├── analysis/        # LOSO partition analysis + failure-case analysis
│   └── paper_tools/     # md2tex_paperB.py, _preflight_latex.py
├── data/
│   ├── hssd_cfg/        # scene configs (obj0.json payload omitted, download separately)
│   ├── hssd_sem_out/    # per-scene semantic object/region tables (25 scenes)
│   └── sigma_calib_out/ # sigma fitting report + tables
├── results/             # table3..10.json, scene/bottleneck CSV, LOSO + failure-case JSON
├── paper/
│   ├── source_md/       # B_01..B_09 authoring sources (Markdown)
│   ├── latex/           # main.tex + sec01..07 + appA_proof + references.bib
│   └── figures/         # fig7 / fig8 / fig9 (pdf + png)
├── README.md
├── LICENSE
└── .gitignore
```

## Quick start

```bash
pip install -r requirements.txt

# 1) sigma calibration from the per-scene tables
python code/calibration/sigma_calib_extract.py
python code/calibration/sigma_calib_fit.py
python code/calibration/sigma_calib_plot.py

# 2) partition campaign (writes table*.json into results/)
python code/sim/run_campaign.py

# 3) bottleneck measurement
python code/sim/measure_bottleneck.py

# 4) LOSO + failure-case analysis
python code/analysis/loso_partition.py
python code/analysis/failcase_analysis.py

# 5) regenerate the LaTeX manuscript
python code/paper_tools/md2tex_paperB.py --out paper/latex
```

## Notes on paths

All machine-specific paths in the released files are replaced by placeholders.
The simulation scripts resolve their inputs relative to their own location, so
the repository can be run from any checkout.

| placeholder | meaning |
|---|---|
| `<DATA_ROOT>` | root containing the downloaded HSSD-Hab / V2U4Real assets |
| `<PROJECT_ROOT>` | the authoring workspace (not needed for reproduction) |
| `<WRITE_ROOT>` | the authoring writing tree (not needed for reproduction) |
| `<HOME>` / `<USER>` | local user paths (scrubbed) |

## Citation

```bibtex
@article{semanticbeliefpartition2026,
  title   = {Where the Peaks Are: Open-Vocabulary Semantic Belief Map Driven Region Partition for Heterogeneous Aerial-Ground Teams in Confined Spaces},
  journal = {IEEE Transactions on Automation Science and Engineering},
  year    = {2026},
  note    = {Under review}
}
```

## License

Apache-2.0 — see [LICENSE](LICENSE).
