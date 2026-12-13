# Agentic AI ETL Arena

> An interactive Streamlit workspace for diagnosing, explaining, and repairing data-pipeline failures with agent-assisted workflows.

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-App-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![Focus](https://img.shields.io/badge/Focus-Data%20Engineering-0F766E)](https://github.com/gopika-13-S/Agentic-ai-etl-arena)

## Overview

Agentic AI ETL Arena turns common data-pipeline incidents into an interactive learning and debugging experience. It works with synthetic transaction data and guides users through detection, diagnosis, repair, validation, and grading of pipeline issues.

The project demonstrates how AI-assisted tooling can support data engineers while keeping validation and verification visible.

## Key capabilities

- Explore a synthetic ETL pipeline through a Streamlit interface
- Detect data-quality and pipeline incidents
- Inspect failure context and suggested fixes
- Apply agent-assisted repairs and verify the results
- Generate incident scenarios and sample data
- Use guided and advanced workflows for experimentation
- Review a narrated product demo included in the repository

## Architecture at a glance

```text
Synthetic data → Pipeline checks → Incident detection → Suggested repair
                                                        ↓
                                                  Verification & grading
                                                        ↓
                                                   Streamlit experience
```

## Tech stack

- Python 3.10+
- Streamlit
- Pandas and CSV-based synthetic data
- Modular agent, pipeline, engine, arena, and grader components

## Run locally

```bash
git clone https://github.com/gopika-13-S/Agentic-ai-etl-arena.git
cd Agentic-ai-etl-arena/PipelineArena_Essential
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\\Scripts\\activate
python -m pip install -r requirements.txt
streamlit run arena/app.py
```

The application uses the included synthetic sample data and creates runtime incident and label files when required.

## Repository structure

```text
PipelineArena_Essential/
├── agent/       # Detection, fixing, guarding, and verification workflows
├── arena/       # Streamlit application and user experience
├── engine/      # Fault and incident generation
├── grader/      # Evaluation and scoring
├── pipeline/    # Pipeline checks and repair logic
├── data/        # Synthetic clean sample data
├── make_data.py # Data-generation helper
└── requirements.txt
```

## Visual preview

![PipelineArena interface](PipelineArena_Essential/arena/assets/hero.jpg)

## Demo

A narrated demonstration is available at [`PipelineArena_Essential/pipelinearena-demo.mp4`](PipelineArena_Essential/pipelinearena-demo.mp4).

## Scope

This project uses synthetic data for educational and demonstration purposes. It is designed to show concepts in data quality, pipeline observability, and AI-assisted debugging—not to process production data without additional security and governance controls.

## Author

**Gopika S** · [GitHub](https://github.com/gopika-13-S)
