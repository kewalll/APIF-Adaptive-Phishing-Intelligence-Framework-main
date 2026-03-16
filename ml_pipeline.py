import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.metrics import classification_report, roc_auc_score, confusion_matrix
import xgboost as xgb
import joblib
import pickle
import warnings
warnings.filterwarnings('ignore')

class MLPipeline:
    def __init__(self):
        self.rf_model = None
        self.xgb_model = None
        self.scaler = StandardScaler()
        self.is_trained = False
        self.feature_names = None

    def train(self, X, y, feature_names=None):
        print("\nTraining ML Pipeline...")

        self.feature_names = feature_names

        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.2, random_state=42, stratify=y
        )

        X_train_scaled = self.scaler.fit_transform(X_train)
        X_test_scaled = self.scaler.transform(X_test)

        print("  Training Random Forest...")
        self.rf_model = RandomForestClassifier(
            n_estimators=50,
            max_depth=8,
            min_samples_split=30,
            min_samples_leaf=15,
            class_weight='balanced',
            max_features='sqrt',
            random_state=42,
            n_jobs=-1
        )
        self.rf_model.fit(X_train_scaled, y_train)

        rf_pred = self.rf_model.predict(X_test_scaled)
        rf_prob = self.rf_model.predict_proba(X_test_scaled)[:, 1]
        rf_auc = roc_auc_score(y_test, rf_prob)

        print(f"    RF AUC: {rf_auc:.4f}")

        print("  Training XGBoost...")
        self.xgb_model = xgb.XGBClassifier(
            n_estimators=50,
            max_depth=4,
            learning_rate=0.03,
            subsample=0.7,
            colsample_bytree=0.7,
            scale_pos_weight=1.0,
            random_state=42,
            eval_metric='logloss'
        )
        self.xgb_model.fit(X_train_scaled, y_train)

        xgb_pred = self.xgb_model.predict(X_test_scaled)
        xgb_prob = self.xgb_model.predict_proba(X_test_scaled)[:, 1]
        xgb_auc = roc_auc_score(y_test, xgb_prob)

        print(f"    XGBoost AUC: {xgb_auc:.4f}")

        ensemble_prob = (rf_prob + xgb_prob) / 2
        ensemble_auc = roc_auc_score(y_test, ensemble_prob)

        print(f"    Ensemble AUC: {ensemble_auc:.4f}")

        self.is_trained = True

        return {
            'RandomForest': {'test_auc': rf_auc},
            'XGBoost': {'test_auc': xgb_auc},
            'ensemble_auc': ensemble_auc
        }

    def predict(self, X, use_model='ensemble'):
        if not self.is_trained:
            raise ValueError("Model not trained yet!")

        X_scaled = self.scaler.transform(X)

        rf_prob = self.rf_model.predict_proba(X_scaled)[:, 1]
        xgb_prob = self.xgb_model.predict_proba(X_scaled)[:, 1]

        ensemble_prob = (rf_prob + xgb_prob) / 2
        predictions = (ensemble_prob > 0.5).astype(int)

        return predictions, ensemble_prob

    def cross_validate(self, X, y, cv=5):
        X_scaled = self.scaler.fit_transform(X)

        rf_scores = cross_val_score(self.rf_model, X_scaled, y, cv=cv, scoring='roc_auc')
        xgb_scores = cross_val_score(self.xgb_model, X_scaled, y, cv=cv, scoring='roc_auc')

        return {
            'RandomForest': {
                'mean_auc': rf_scores.mean(),
                'std_auc': rf_scores.std()
            },
            'XGBoost': {
                'mean_auc': xgb_scores.mean(),
                'std_auc': xgb_scores.std()
            }
        }

    def get_feature_importance(self):
        if not self.is_trained:
            return {}

        rf_imp = self.rf_model.feature_importances_
        xgb_imp = self.xgb_model.feature_importances_
        avg_imp = (rf_imp + xgb_imp) / 2

        if self.feature_names:
            return dict(zip(self.feature_names, avg_imp))
        return {}

    def save_models(self, prefix):
        joblib.dump(self.rf_model, f'{prefix}_rf_model.pkl')
        joblib.dump(self.xgb_model, f'{prefix}_xgb_model.pkl')
        joblib.dump(self.scaler, f'{prefix}_scaler.pkl')

        metadata = {
            'feature_names': self.feature_names,
            'is_trained': self.is_trained
        }
        with open(f'{prefix}_metadata.pkl', 'wb') as f:
            pickle.dump(metadata, f)

        print(f"ML models saved with prefix: {prefix}")

    def load_models(self, prefix):
        self.rf_model = joblib.load(f'{prefix}_rf_model.pkl')
        self.xgb_model = joblib.load(f'{prefix}_xgb_model.pkl')
        self.scaler = joblib.load(f'{prefix}_scaler.pkl')

        with open(f'{prefix}_metadata.pkl', 'rb') as f:
            metadata = pickle.load(f)
        self.feature_names = metadata.get('feature_names')
        self.is_trained = True

        print(f"ML models loaded from prefix: {prefix}")

