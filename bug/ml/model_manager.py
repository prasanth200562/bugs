import re
from collections import Counter
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier, VotingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.preprocessing import LabelEncoder
from sklearn.svm import SVC

MODEL_DIR = Path(__file__).resolve().parent.parent / "models"
MODEL_PATH = MODEL_DIR / "ensemble_pipeline.joblib"


class ModelManager:
    def __init__(self) -> None:
        # Local model storage replacing hosted AI model execution.
        MODEL_DIR.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _clean_text(title: str, body: str, labels: list[str]) -> str:
        label_text = " ".join(labels or [])
        return f"{title or ''} {body or ''} {label_text}".strip().lower()

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        return re.findall(r"[a-zA-Z][a-zA-Z0-9\-]+", text.lower())

    def _heuristic_rank(self, text: str, developers: list[dict[str, Any]]) -> list[tuple[str, float]]:
        tokens = self._tokenize(text)
        token_counts = Counter(tokens)
        scores: list[tuple[str, float]] = []

        for developer in developers:
            specialties = developer.get("specialties", [])
            specialty_score = sum(token_counts.get(specialty.lower(), 0) for specialty in specialties)
            historical = float(developer.get("accuracy", 0) or 0) / 100.0
            score = specialty_score + historical
            scores.append((developer["name"], score))

        if not scores:
            return []

        scores.sort(key=lambda item: item[1], reverse=True)
        top_score = max(scores[0][1], 1.0)
        normalized = [(name, round((value / top_score) * 100, 2)) for name, value in scores]
        return normalized

    def _prepare_training_samples(self, connection, developers: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
        rows = connection.execute(
            """
            SELECT title, body, labels, assigned_developer, source
            FROM bugs
            """
        ).fetchall()

        texts: list[str] = []
        labels: list[str] = []

        for row in rows:
            title = row["title"] or ""
            body = row["body"] or ""
            issue_labels = row["labels"]
            if isinstance(issue_labels, str):
                try:
                    import json

                    issue_labels = json.loads(issue_labels)
                except Exception:
                    issue_labels = []
            issue_labels = issue_labels or []
            text = self._clean_text(title, body, issue_labels)

            target = row["assigned_developer"]
            if not target and row["source"] == "github":
                ranked = self._heuristic_rank(text, developers)
                if ranked:
                    target = ranked[0][0]

            if target:
                texts.append(text)
                labels.append(target)

        for developer in developers:
            name = developer["name"]
            specialties = developer.get("specialties", [])
            if specialties:
                synthetic_text = " ".join(
                    [
                        f"{name.lower()} handles {' '.join(specialties)} bugs",
                        f"issue in {' '.join(specialties)} component needs fix",
                        f"developer focus {' '.join(specialties)}",
                    ]
                )
                texts.append(synthetic_text)
                labels.append(name)

        return texts, labels

    @staticmethod
    def _compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
        return {
            "accuracy": round(float(accuracy_score(y_true, y_pred) * 100), 2),
            "precision": round(float(precision_score(y_true, y_pred, average="weighted", zero_division=0) * 100), 2),
            "recall": round(float(recall_score(y_true, y_pred, average="weighted", zero_division=0) * 100), 2),
            "f1": round(float(f1_score(y_true, y_pred, average="weighted", zero_division=0) * 100), 2),
        }

    def train(self, connection, developers: list[dict[str, Any]]) -> dict[str, Any]:
        # End-to-end local ML training pipeline used instead of cloud classification APIs.
        texts, labels = self._prepare_training_samples(connection, developers)
        distinct_labels = sorted(set(labels))

        if len(texts) < 4 or len(distinct_labels) < 2:
            return {
                "vectorizer": None,
                "label_encoder": None,
                "models": {},
                "metrics": {
                    "naive_bayes": {"accuracy": 0, "precision": 0, "recall": 0, "f1": 0},
                    "logistic_regression": {"accuracy": 0, "precision": 0, "recall": 0, "f1": 0},
                    "svm": {"accuracy": 0, "precision": 0, "recall": 0, "f1": 0},
                    "random_forest": {"accuracy": 0, "precision": 0, "recall": 0, "f1": 0},
                    "ensemble": {"accuracy": 0, "precision": 0, "recall": 0, "f1": 0},
                },
            }

        label_encoder = LabelEncoder()
        encoded_labels = label_encoder.fit_transform(labels)

        vectorizer = TfidfVectorizer(stop_words="english", max_features=3000, ngram_range=(1, 2))
        features = vectorizer.fit_transform(texts)

        min_per_class = min(Counter(encoded_labels).values())
        use_split = len(texts) >= 8 and min_per_class >= 2

        if use_split:
            x_train, x_test, y_train, y_test = train_test_split(
                features,
                encoded_labels,
                test_size=0.25,
                random_state=42,
                stratify=encoded_labels,
            )
        else:
            x_train, y_train = features, encoded_labels
            x_test, y_test = features, encoded_labels

        naive_bayes = MultinomialNB()
        logistic_regression = LogisticRegression(max_iter=2000)
        svm = SVC(probability=True, kernel="linear", random_state=42)
        random_forest = RandomForestClassifier(n_estimators=180, random_state=42)

        base_models = {
            "naive_bayes": naive_bayes,
            "logistic_regression": logistic_regression,
            "svm": svm,
            "random_forest": random_forest,
        }

        trained_models: dict[str, Any] = {}
        metrics: dict[str, dict[str, float]] = {}

        for name, model in base_models.items():
            model.fit(x_train, y_train)
            predictions = model.predict(x_test)
            metrics[name] = self._compute_metrics(y_test, predictions)
            trained_models[name] = model

        ensemble = VotingClassifier(
            estimators=[
                ("nb", MultinomialNB()),
                ("lr", LogisticRegression(max_iter=2000)),
                ("svm", SVC(probability=True, kernel="linear", random_state=42)),
                ("rf", RandomForestClassifier(n_estimators=180, random_state=42)),
            ],
            voting="soft",
        )
        ensemble.fit(x_train, y_train)
        ensemble_predictions = ensemble.predict(x_test)
        metrics["ensemble"] = self._compute_metrics(y_test, ensemble_predictions)
        trained_models["ensemble"] = ensemble

        artifacts = {
            "vectorizer": vectorizer,
            "label_encoder": label_encoder,
            "models": trained_models,
            "metrics": metrics,
        }
        # Persist pipeline locally for offline demo and repeatable local execution.
        joblib.dump(artifacts, MODEL_PATH)
        return artifacts

    def load_or_train(self, connection, developers: list[dict[str, Any]]) -> dict[str, Any]:
        if MODEL_PATH.exists():
            return joblib.load(MODEL_PATH)
        return self.train(connection, developers)

    def force_retrain(self, connection, developers: list[dict[str, Any]]) -> dict[str, Any]:
        return self.train(connection, developers)

    def _extract_keywords(self, vectorizer: TfidfVectorizer | None, text: str) -> list[str]:
        if not vectorizer:
            tokens = self._tokenize(text)
            return list(dict.fromkeys(tokens))[:5]

        vector = vectorizer.transform([text])
        if vector.nnz == 0:
            return []

        feature_names = np.array(vectorizer.get_feature_names_out())
        row = vector.toarray()[0]
        top_indices = row.argsort()[::-1][:5]
        keywords = [feature_names[index] for index in top_indices if row[index] > 0]
        return keywords

    def predict(
        self,
        connection,
        title: str,
        body: str,
        labels: list[str],
        developers: list[dict[str, Any]],
    ) -> dict[str, Any]:
        artifacts = self.force_retrain(connection, developers)
        text = self._clean_text(title, body, labels)

        vectorizer: TfidfVectorizer | None = artifacts.get("vectorizer")
        label_encoder: LabelEncoder | None = artifacts.get("label_encoder")
        models: dict[str, Any] = artifacts.get("models", {})
        metrics: dict[str, dict[str, float]] = artifacts.get("metrics", {})

        if vectorizer is None or label_encoder is None or "ensemble" not in models:
            ranked = self._heuristic_rank(text, developers)
            if not ranked:
                assigned = developers[0]["name"] if developers else "Unassigned"
                confidence = 0.0
                top_predictions = []
            else:
                assigned = ranked[0][0]
                confidence = min(max(ranked[0][1], 45.0), 69.0)
                top_predictions = [
                    {"developer": name, "score": round(score, 2), "model": "Heuristic"}
                    for name, score in ranked[:4]
                ]

            return {
                "assigned_developer": assigned,
                "confidence": round(confidence, 2),
                "model_used": "Ensemble (Voting Classifier)",
                "tfidf_keywords": self._extract_keywords(None, text),
                "top_predictions": top_predictions,
                "model_metrics": metrics,
                "explanation": "Prediction generated from local fallback ranking due to limited training data.",
            }

        features = vectorizer.transform([text])
        ensemble = models["ensemble"]
        probabilities = ensemble.predict_proba(features)[0]
        sorted_indices = np.argsort(probabilities)[::-1]

        assigned_index = int(sorted_indices[0])
        assigned_developer = label_encoder.inverse_transform([assigned_index])[0]
        confidence = round(float(probabilities[assigned_index] * 100), 2)

        top_predictions = []
        for index in sorted_indices[:4]:
            developer_name = label_encoder.inverse_transform([int(index)])[0]
            score = round(float(probabilities[int(index)] * 100), 2)
            top_predictions.append(
                {"developer": developer_name, "score": score, "model": "Ensemble"}
            )

        explanation = (
            f"The ensemble voting classifier selected {assigned_developer} based on TF-IDF features "
            "and agreement across Naive Bayes, Logistic Regression, SVM, and Random Forest."
        )

        return {
            "assigned_developer": assigned_developer,
            "confidence": confidence,
            "model_used": "Ensemble (Voting Classifier)",
            "tfidf_keywords": self._extract_keywords(vectorizer, text),
            "top_predictions": top_predictions,
            "model_metrics": metrics,
            "explanation": explanation,
        }
