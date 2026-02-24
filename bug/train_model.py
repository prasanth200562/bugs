from database import get_connection, init_db
from ml.model_manager import ModelManager


def main() -> None:
    init_db()
    manager = ModelManager()

    with get_connection() as connection:
        developers = []
        rows = connection.execute("SELECT * FROM developers ORDER BY name").fetchall()
        for row in rows:
            import json

            developers.append(
                {
                    "name": row["name"],
                    "specialties": json.loads(row["specialties"]),
                    "accuracy": row["accuracy"],
                }
            )

        artifacts = manager.force_retrain(connection, developers)
        print("Training completed.")
        print("Saved local artifacts to models/ensemble_pipeline.joblib")
        print("Model metrics:")
        for model_name, metric_values in artifacts.get("metrics", {}).items():
            print(f"- {model_name}: {metric_values}")


if __name__ == "__main__":
    main()
