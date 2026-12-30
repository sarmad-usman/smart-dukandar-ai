# ML training

Open `backend/train_models.ipynb` in VS Code (Jupyter extension), select the `.venv` kernel and run all cells.
It creates the datasets (`ml/data/*.csv`), the graphs (`ml/plots/*.png`), the models (`ml/models/`) and `metrics.json`.

Without the notebook: `python -m ml.train` (models and metrics only, no graphs).
Three tests in `tests/test_ml.py` need the trained models, so run `python -m pytest -q` after training.
