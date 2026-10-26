"""
Clinical Diabetes Inference & Risk Stratification Engine.

Provides:
    - Preprocessing of raw patient clinical vitals matching training pipeline
    - Real-time prediction using the best federated global model
    - Clinical biomarker anomaly detection (ADA Guidelines)
    - Multi-tiered risk stratification (Low, Moderate, High, Critical)
    - Actionable physician/patient recommendations
"""

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import torch

from models.diabetes_net import DiabetesNet, FEATURE_NAMES


class DiabetesInferenceEngine:
    """
    Inference Engine for evaluating patient diabetes risk using federated models.
    """

    def __init__(
        self,
        checkpoint_path: str = "./checkpoints/global_model_best.pt",
        scaler_path: str = "./data/scaler_params.json",
    ):
        self.checkpoint_path = checkpoint_path
        self.scaler_path = scaler_path
        self.model: Optional[DiabetesNet] = None
        self.scaler_params: Optional[Dict[str, Any]] = None
        self.is_loaded = False

        self._load_scaler()
        self._load_model()

    def _load_scaler(self):
        """Load feature standardization and imputation parameters."""
        if os.path.exists(self.scaler_path):
            with open(self.scaler_path, "r") as f:
                self.scaler_params = json.load(f)
        else:
            # Fallback clinical population defaults for Pima Indians
            self.scaler_params = {
                "feature_names": FEATURE_NAMES,
                "medians": {
                    "Glucose": 117.0,
                    "BloodPressure": 72.0,
                    "SkinThickness": 29.0,
                    "Insulin": 125.0,
                    "BMI": 32.3,
                },
                "mean": [3.8, 121.0, 72.4, 29.1, 140.7, 32.4, 0.47, 33.2],
                "scale": [3.37, 30.5, 12.1, 8.8, 86.3, 6.9, 0.33, 11.7],
            }

    def _load_model(self):
        """Load trained PyTorch federated model weights."""
        self.model = DiabetesNet(input_dim=8, hidden_dim=64, num_classes=2)
        if os.path.exists(self.checkpoint_path):
            try:
                state_dict = torch.load(self.checkpoint_path, map_location="cpu", weights_only=True)
                self.model.load_state_dict(state_dict)
                self.model.eval()
                self.is_loaded = True
                print(f"[InferenceEngine] Loaded model checkpoint from {self.checkpoint_path}")
            except Exception as e:
                print(f"[InferenceEngine] Warning: Could not load checkpoint ({e}). Using initialized weights.")
                self.is_loaded = False
        else:
            self.model.eval()
            self.is_loaded = False

    def reload(self):
        """Reload weights and scalers after new FL rounds."""
        self._load_scaler()
        self._load_model()

    def preprocess_patient(self, vitals: Dict[str, float]) -> np.ndarray:
        """
        Convert raw patient vital inputs into scaled tensor matching training preprocessing.
        """
        medians = self.scaler_params.get("medians", {})
        mean = np.array(self.scaler_params["mean"], dtype=np.float32)
        scale = np.array(self.scaler_params["scale"], dtype=np.float32)

        raw_values = []
        for feat in FEATURE_NAMES:
            val = float(vitals.get(feat, 0.0))
            # Handle biological zero
            if feat in medians and val <= 0.0:
                val = float(medians[feat])
            raw_values.append(val)

        arr = np.array(raw_values, dtype=np.float32)
        scaled = (arr - mean) / np.where(scale == 0, 1.0, scale)
        return scaled

    def analyze_biomarkers(self, vitals: Dict[str, float]) -> List[Dict[str, Any]]:
        """
        Evaluate individual patient vitals against clinical thresholds (ADA Guidelines).
        """
        findings = []

        glucose = vitals.get("Glucose", 0.0)
        if glucose >= 200:
            findings.append({
                "biomarker": "Glucose",
                "value": f"{glucose} mg/dL",
                "status": "CRITICAL",
                "message": "Severe Hyperglycemia (meets diabetic threshold >=200 mg/dL).",
            })
        elif glucose >= 140:
            findings.append({
                "biomarker": "Glucose",
                "value": f"{glucose} mg/dL",
                "status": "ELEVATED",
                "message": "Impaired Glucose Tolerance (Prediabetic range 140-199 mg/dL).",
            })
        elif 0 < glucose < 70:
            findings.append({
                "biomarker": "Glucose",
                "value": f"{glucose} mg/dL",
                "status": "WARNING",
                "message": "Hypoglycemia (<70 mg/dL).",
            })

        bmi = vitals.get("BMI", 0.0)
        if bmi >= 35:
            findings.append({
                "biomarker": "BMI",
                "value": f"{bmi:.1f} kg/m2",
                "status": "CRITICAL",
                "message": "Class II/III Obesity (High metabolic syndrome risk).",
            })
        elif bmi >= 30:
            findings.append({
                "biomarker": "BMI",
                "value": f"{bmi:.1f} kg/m2",
                "status": "ELEVATED",
                "message": "Class I Obesity (Increased insulin resistance).",
            })
        elif bmi >= 25:
            findings.append({
                "biomarker": "BMI",
                "value": f"{bmi:.1f} kg/m2",
                "status": "WARNING",
                "message": "Overweight (Moderate risk factor).",
            })

        bp = vitals.get("BloodPressure", 0.0)
        if bp >= 90:
            findings.append({
                "biomarker": "Blood Pressure",
                "value": f"{bp} mm Hg (diastolic)",
                "status": "ELEVATED",
                "message": "Stage 2 Diastolic Hypertension.",
            })
        elif bp >= 80:
            findings.append({
                "biomarker": "Blood Pressure",
                "value": f"{bp} mm Hg (diastolic)",
                "status": "WARNING",
                "message": "Stage 1 Diastolic Hypertension.",
            })

        age = vitals.get("Age", 0.0)
        if age >= 45:
            findings.append({
                "biomarker": "Age",
                "value": f"{int(age)} yrs",
                "status": "INFO",
                "message": "Age >= 45 is a recognized demographic risk factor (ADA).",
            })

        dpf = vitals.get("DiabetesPedigreeFunction", 0.0)
        if dpf >= 0.8:
            findings.append({
                "biomarker": "Diabetes Pedigree",
                "value": f"{dpf:.3f}",
                "status": "ELEVATED",
                "message": "High genetic / hereditary predisposition.",
            })

        return findings

    def predict_patient(self, vitals: Dict[str, float]) -> Dict[str, Any]:
        """
        Run inference on a single patient vital record.

        Returns comprehensive diagnostic dictionary.
        """
        scaled_features = self.preprocess_patient(vitals)
        tensor_input = torch.FloatTensor(scaled_features).unsqueeze(0)  # (1, 8)

        with torch.no_grad():
            probs = self.model.predict_proba(tensor_input).squeeze(0).numpy()

        p_healthy = float(probs[0])
        p_diabetic = float(probs[1])

        # Risk Stratification Tier
        if p_diabetic >= 0.85:
            risk_tier = "CRITICAL"
            risk_color = "#ef4444"  # Red
            badge_text = "High Certainty Diabetic"
            recommendation = "Immediate physician consultation and confirmatory venous fasting plasma glucose / HbA1c testing indicated."
        elif p_diabetic >= 0.65:
            risk_tier = "HIGH"
            risk_color = "#f97316"  # Orange
            badge_text = "Elevated Diabetes Risk"
            recommendation = "Schedule oral glucose tolerance test (OGTT). Initiate lifestyle and medical nutrition intervention."
        elif p_diabetic >= 0.35:
            risk_tier = "MODERATE"
            risk_color = "#f59e0b"  # Amber
            badge_text = "Borderline / Prediabetes Risk"
            recommendation = "Repeat screening in 3-6 months. Recommend active weight management and regular cardiovascular exercise."
        else:
            risk_tier = "LOW"
            risk_color = "#10b981"  # Emerald Green
            badge_text = "Low Diabetes Risk"
            recommendation = "Patient biomarkers are within manageable limits. Continue standard annual wellness screening."

        biomarker_findings = self.analyze_biomarkers(vitals)

        return {
            "diabetic_probability": round(p_diabetic, 4),
            "healthy_probability": round(p_healthy, 4),
            "risk_percentage": round(p_diabetic * 100, 1),
            "risk_tier": risk_tier,
            "risk_color": risk_color,
            "badge_text": badge_text,
            "recommendation": recommendation,
            "biomarker_findings": biomarker_findings,
            "model_loaded": self.is_loaded,
        }


if __name__ == "__main__":
    engine = DiabetesInferenceEngine()
    test_patient = {
        "Pregnancies": 6,
        "Glucose": 148,
        "BloodPressure": 72,
        "SkinThickness": 35,
        "Insulin": 0,
        "BMI": 33.6,
        "DiabetesPedigreeFunction": 0.627,
        "Age": 50,
    }
    result = engine.predict_patient(test_patient)
    print("Inference Test Result:")
    print(json.dumps(result, indent=2))
