# PipelineArena

PipelineArena is a Streamlit demo for exploring a synthetic data pipeline, diagnosing incidents, and applying agent-assisted repairs.

The repository includes the narrated 1080p demo video as `pipelinearena-demo.mp4`. It is encoded in H.264/AAC and compressed to fit GitHub's browser upload size limit.

## Run locally

1. Install Python 3.10 or newer.
2. From this folder, install dependencies:

   ```bash
   python -m pip install -r requirements.txt
   ```

3. Start the app:

   ```bash
   streamlit run arena/app.py
   ```

The app creates runtime-generated incident and label files when needed. The included sample CSV contains synthetic data.

## What's included

- `agent/`, `arena/`, `easy/`, `engine/`, `grader/`, `pipeline/`: application runtime code and required assets.
- `data/clean/transactions.csv`: small synthetic sample dataset.
- `make_data.py`, `run_demo.py`: data-generation and launch helpers.
- `.streamlit/`, `requirements.txt`: app configuration and dependencies.
- `pipelinearena-demo.mp4`: narrated product demo.

This is a compact upload package: tests, benchmark scripts, optional documentation, generated runtime outputs, caches, and the local virtual environment are intentionally excluded.
