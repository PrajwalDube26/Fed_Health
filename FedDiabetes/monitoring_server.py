"""
FedDiabetes Monitoring Server

FastAPI-based server that exposes:
    - Real-time Federated Learning training metrics per round (from logs/server_metrics.csv)
    - Global model performance summary & best metrics (Accuracy, ROC-AUC, Macro-F1)
    - Hospital node cohort distributions (from data/client_summary.json)
    - Real-time patient diabetes risk prediction API (POST /api/predict)
    - Interactive web dashboard (served from dashboard/)

Run:
    uvicorn monitoring_server:app --reload --port 8001
"""

import csv
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from clinical.inference_engine import DiabetesInferenceEngine
from models.diabetes_net import DiabetesNet
from utils.data_loader import DiabetesDataset
from utils.metrics import evaluate_model

ROOT_DIR = Path(__file__).resolve().parent
LOGS_DIR = ROOT_DIR / "logs"
DATA_DIR = ROOT_DIR / "data"
CHECKPOINTS_DIR = ROOT_DIR / "checkpoints"
DASHBOARD_DIR = ROOT_DIR / "dashboard"
METRICS_CSV = LOGS_DIR / "server_metrics.csv"
SUMMARY_JSON = DATA_DIR / "client_summary.json"

app = FastAPI(
    title="FedDiabetes Monitoring & Clinical Intelligence API",
    description="Federated Diabetes Risk Diagnosis & Multi-Node Performance Monitoring",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Instantiate Clinical Inference Engine
inference_engine = DiabetesInferenceEngine(
    checkpoint_path=str(CHECKPOINTS_DIR / "global_model_best.pt"),
    scaler_path=str(DATA_DIR / "scaler_params.json"),
)


class PatientInput(BaseModel):
    Pregnancies: float = Field(default=1.0, ge=0, le=25, description="Number of pregnancies")
    Glucose: float = Field(default=120.0, ge=0, le=400, description="Plasma glucose (mg/dL)")
    BloodPressure: float = Field(default=70.0, ge=0, le=250, description="Diastolic blood pressure (mm Hg)")
    SkinThickness: float = Field(default=20.0, ge=0, le=120, description="Triceps skin fold thickness (mm)")
    Insulin: float = Field(default=80.0, ge=0, le=1000, description="2-Hour serum insulin (mu U/ml)")
    BMI: float = Field(default=28.0, ge=0, le=80, description="Body mass index (kg/m^2)")
    DiabetesPedigreeFunction: float = Field(default=0.45, ge=0.01, le=3.0, description="Diabetes pedigree function score")
    Age: float = Field(default=35.0, ge=1, le=120, description="Patient age (years)")


def _parse_float(val: Any) -> float:
    try:
        return float(val)
    except (ValueError, TypeError):
        return 0.0


@app.get("/api/metrics")
def get_metrics() -> List[Dict[str, Any]]:
    """Return array of FL round metrics from CSV log."""
    if not METRICS_CSV.exists():
        return []

    records = []
    try:
        with open(METRICS_CSV, "r", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                parsed = {
                    "timestamp": row.get("timestamp", ""),
                    "round": int(row.get("round", 0)),
                    "loss": _parse_float(row.get("loss", 0.0)),
                    "accuracy": _parse_float(row.get("accuracy", 0.0)),
                    "macro_f1": _parse_float(row.get("macro_f1", 0.0)),
                    "f1_diabetic": _parse_float(row.get("f1_diabetic", 0.0)),
                    "sensitivity": _parse_float(row.get("sensitivity", 0.0)),
                    "specificity": _parse_float(row.get("specificity", 0.0)),
                    "precision": _parse_float(row.get("precision", 0.0)),
                    "roc_auc": _parse_float(row.get("roc_auc", 0.5)),
                    "brier_score": _parse_float(row.get("brier_score", 0.0)),
                }
                records.append(parsed)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading metrics: {e}")

    return records


@app.get("/api/summary")
def get_summary() -> Dict[str, Any]:
    """Return top-level summary KPIs and model status."""
    metrics = get_metrics()
    best_checkpoint = CHECKPOINTS_DIR / "global_model_best.pt"

    if not metrics:
        return {
            "status": "AWAITING_TRAINING",
            "total_rounds": 0,
            "current_round": 0,
            "best_accuracy": 0.0,
            "best_roc_auc": 0.0,
            "best_macro_f1": 0.0,
            "best_sensitivity": 0.0,
            "best_round": 0,
            "has_best_model": best_checkpoint.exists(),
        }

    best_round_data = max(metrics, key=lambda m: (m.get("roc_auc", 0.0) + m.get("accuracy", 0.0)))
    latest_round = metrics[-1]

    return {
        "status": "TRAINED" if best_checkpoint.exists() else "TRAINING_IN_PROGRESS",
        "total_rounds": len(metrics),
        "current_round": latest_round["round"],
        "latest_accuracy": latest_round["accuracy"],
        "latest_roc_auc": latest_round["roc_auc"],
        "latest_loss": latest_round["loss"],
        "best_accuracy": max(m["accuracy"] for m in metrics),
        "best_roc_auc": max(m["roc_auc"] for m in metrics),
        "best_macro_f1": max(m["macro_f1"] for m in metrics),
        "best_sensitivity": max(m["sensitivity"] for m in metrics),
        "best_round": best_round_data["round"],
        "has_best_model": best_checkpoint.exists(),
    }


@app.get("/api/nodes")
def get_hospital_nodes() -> Dict[str, Any]:
    """Return hospital client node distributions and metadata."""
    if SUMMARY_JSON.exists():
        try:
            with open(SUMMARY_JSON, "r") as f:
                return json.load(f)
        except Exception:
            pass

    # Default fallback description
    return {
        "num_clients": 3,
        "dirichlet_alpha": 0.5,
        "clients": [
            {
                "client_id": 1,
                "hospital_name": "Apollo Endocrinology & Diabetes Center",
                "total_samples": 205,
                "non_diabetic": 110,
                "diabetic": 95,
                "diabetic_ratio": 0.4634,
            },
            {
                "client_id": 2,
                "hospital_name": "Metro Family Health Center",
                "total_samples": 220,
                "non_diabetic": 165,
                "diabetic": 55,
                "diabetic_ratio": 0.2500,
            },
            {
                "client_id": 3,
                "hospital_name": "Fortis Community Metabolic Clinic",
                "total_samples": 189,
                "non_diabetic": 125,
                "diabetic": 64,
                "diabetic_ratio": 0.3386,
            },
        ],
    }


@app.post("/api/predict")
def predict_patient(patient: PatientInput) -> Dict[str, Any]:
    """
    Perform real-time diabetes risk assessment on patient biomarkers using the federated global model.
    """
    vitals = patient.model_dump()
    result = inference_engine.predict_patient(vitals)
    return result


@app.post("/api/reload")
def reload_model() -> Dict[str, Any]:
    """Reload inference model checkpoint after new FL rounds complete."""
    inference_engine.reload()
    return {
        "reloaded": True,
        "is_model_loaded": inference_engine.is_loaded,
        "checkpoint": str(CHECKPOINTS_DIR / "global_model_best.pt"),
    }


# Static files and frontend dashboard mounting
if (DASHBOARD_DIR / "static").exists():
    app.mount("/static", StaticFiles(directory=str(DASHBOARD_DIR / "static")), name="static")


@app.get("/")
def serve_dashboard():
    index_file = DASHBOARD_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {
        "message": "FedDiabetes API Online. Dashboard index.html will be served once created.",
        "api_docs": "/docs",
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
