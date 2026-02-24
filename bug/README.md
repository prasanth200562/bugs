# Intelligent Bug Analysis and Developer Assignment (Local)

This project is fully local and offline-demo ready.

## Local Technology Stack

- Python
- Flask
- Scikit-learn
- SQLite
- HTML / CSS / JavaScript

## What Was Replaced

- Cloud edge functions were replaced by Flask REST routes in `app.py`.
- Managed cloud database was replaced by local SQLite in `data/bugs.db` via `database.py`.
- Managed authentication was replaced by local password verification (`password = developer`).
- External hosted AI inference was replaced by local scikit-learn models in `ml/model_manager.py`.

## Implemented ML Pipeline

- TF-IDF feature extraction
- Naive Bayes
- Logistic Regression
- Support Vector Machine
- Random Forest
- Ensemble Voting Classifier (final decision)

The trained pipeline is saved locally using Joblib inside the `models/` folder.

## Core Functional Behavior

1. Bug analysis and automatic developer assignment.
2. Uses GitHub VS Code issues as real data source.
3. Evaluation metrics: Accuracy, Precision, Recall, F1-Score.
4. Shows predicted developer name and confidence.
5. If confidence is below 70%, bug is routed to manual assignment with top 4 developers.
6. User panel includes:
	- Manual bug input
	- GitHub data collection by issue count
	- Data storage page
	- Delete bug
7. Developer panel includes:
	- Password-protected login
	- Shows only bugs assigned to selected developer
	- Mark solved / delete bug
8. Deleting from either panel removes the same bug globally.

## Run Locally

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000` in your browser.

## Project Structure

- `app.py` - Flask app and REST API routes
- `database.py` - SQLite schema, seed data, helpers
- `ml/model_manager.py` - training, model persistence, and prediction logic
- `train_model.py` - standalone training script for local model artifacts
- `predict_bug.py` - standalone prediction script for CLI testing
- `schema.sql` - SQLite schema definition
- `templates/index.html` - single-page style frontend layout
- `static/css/styles.css` - frontend styling
- `static/js/app.js` - frontend behavior and API integration
- `models/` - persisted Joblib model artifacts
- `data/` - SQLite database file
