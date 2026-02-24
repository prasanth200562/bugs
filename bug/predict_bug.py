import argparse

from database import get_connection, init_db
from ml.model_manager import ModelManager


def main() -> None:
    parser = argparse.ArgumentParser(description="Predict developer assignment for a bug.")
    parser.add_argument("--title", required=True, help="Bug title")
    parser.add_argument("--body", default="", help="Bug description")
    parser.add_argument("--labels", default="", help="Comma-separated labels")
    args = parser.parse_args()

    labels = [label.strip() for label in args.labels.split(",") if label.strip()]

    init_db()
    manager = ModelManager()

    with get_connection() as connection:
        rows = connection.execute("SELECT * FROM developers ORDER BY name").fetchall()
        developers = []
        for row in rows:
            import json

            developers.append(
                {
                    "name": row["name"],
                    "specialties": json.loads(row["specialties"]),
                    "accuracy": row["accuracy"],
                }
            )

        prediction = manager.predict(connection, args.title, args.body, labels, developers)

    print("Prediction:")
    print(f"Assigned developer: {prediction['assigned_developer']}")
    print(f"Confidence: {prediction['confidence']}%")
    print(f"Model: {prediction['model_used']}")
    print(f"TF-IDF keywords: {prediction['tfidf_keywords']}")
    print(f"Top predictions: {prediction['top_predictions']}")


if __name__ == "__main__":
    main()
