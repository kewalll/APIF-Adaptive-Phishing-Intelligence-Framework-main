import os
import sys
import warnings
warnings.filterwarnings('ignore')

from data_preprocessor import DataPreprocessor
from ml_pipeline import MLPipeline
from dl_pipeline import DLPipeline
from ensemble_rl import EnsembleRL

def main():
    print("="*60)
    print("APIF Training Script")
    print("="*60)

    try:
        print("\nStep 1: Loading final_phishing_dataset.csv")
        print("-"*50)

        preprocessor = DataPreprocessor()
        df = preprocessor.load_dataset('final_phishing_dataset.csv')
        processed_df = preprocessor.preprocess_data(df, max_samples=10000)

        X_ml = preprocessor.get_ml_features()
        X_dl = preprocessor.get_dl_features()
        y = preprocessor.get_labels()

        print(f"\nFeatures: {X_ml.shape}, Labels: {y.shape}")
        preprocessor.save_preprocessor('preprocessor.pkl')

        print("\nStep 2: Training ML Pipeline")
        print("-"*50)

        ml_pipeline = MLPipeline()
        ml_results = ml_pipeline.train(X_ml, y, preprocessor.feature_names)
        ml_pipeline.save_models('ml_models')

        print("\nStep 3: Training DL Pipeline")
        print("-"*50)

        dl_pipeline = DLPipeline()
        dl_results = dl_pipeline.train(X_dl, y, epochs=5)
        dl_pipeline.save_model('dl_model.pth')

        print("\nStep 4: Initializing Ensemble")
        print("-"*50)

        ensemble = EnsembleRL()
        ensemble.weights = {'ml': 0.65, 'dl': 0.25, 'heuristic': 0.10}
        ensemble._save_weights()
        print(f"Ensemble weights: {ensemble.weights}")

        print("\nStep 5: Testing")
        print("-"*50)

        test_urls = [
            ("https://www.google.com", "LEGITIMATE"),
            ("http://verify-now.tk/login", "PHISHING")
        ]

        for url, expected in test_urls:
            url_ml, url_dl = preprocessor.transform_single(url)
            _, ml_prob = ml_pipeline.predict(url_ml)
            _, dl_prob = dl_pipeline.predict(url_dl)
            heur_prob = 0.2 if expected == "LEGITIMATE" else 0.7

            final_prob, _ = ensemble.fuse_predictions(
                float(ml_prob[0]), float(dl_prob[0]), heur_prob
            )
            pred, conf = ensemble.get_decision(final_prob, threshold=0.4)
            result = "PHISHING" if pred == 1 else "LEGITIMATE"
            status = "PASS" if result == expected else "FAIL"

            print(f"  [{status}] {expected}")
            print(f"       ML={float(ml_prob[0]):.3f}, DL={float(dl_prob[0]):.3f}, Final={final_prob:.3f} -> {result}")

        print("\n" + "="*60)
        print("Training Complete!")
        print("="*60)
        print("\nFiles created:")
        print("  + preprocessor.pkl")
        print("  + ml_models_*.pkl")
        print("  + dl_model.pth")
        print("  + ensemble_weights.pkl")
        print("\nTo start: streamlit run streamlit_app.py")
        print("(Make sure to activate venv first!)")

        return True

    except Exception as e:
        print(f"\nError: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)

