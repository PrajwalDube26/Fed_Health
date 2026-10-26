"""
Clinical Evaluation Metrics for Federated Diabetes Diagnosis.

Computes:
- Accuracy
- Sensitivity (Recall of diabetic class) - critical in medical screening
- Specificity (Recall of healthy class)
- Precision (Positive Predictive Value)
- Negative Predictive Value (NPV)
- Diabetic F1 & Macro-F1
- ROC-AUC (Area Under Receiver Operating Characteristic Curve)
- Confusion Matrix & Brier Score
"""

import csv
from datetime import datetime
import os
from typing import Dict, Optional, Tuple

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
import torch

CLASS_NAMES = ["Non-Diabetic", "Diabetic"]


def compute_clinical_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_prob: Optional[np.ndarray] = None,
) -> Dict[str, float]:
    """
    Compute comprehensive clinical diagnostic metrics.

    Args:
        y_true: Ground truth binary targets (N,)
        y_pred: Predicted class labels (N,)
        y_prob: Predicted positive class probabilities (N,) or (N, 2)

    Returns:
        Dictionary of clinical metrics.
    """
    metrics: Dict[str, float] = {}

    metrics["accuracy"] = float(accuracy_score(y_true, y_pred))
    metrics["macro_f1"] = float(f1_score(y_true, y_pred, average="macro", zero_division=0))
    metrics["f1_diabetic"] = float(f1_score(y_true, y_pred, pos_label=1, zero_division=0))
    metrics["f1_nondiabetic"] = float(f1_score(y_true, y_pred, pos_label=0, zero_division=0))

    # Confusion Matrix components
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = cm.ravel() if cm.size == 4 else (0, 0, 0, 0)

    # Sensitivity / True Positive Rate (Recall of Diabetic class)
    sensitivity = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    metrics["sensitivity"] = float(sensitivity)
    metrics["recall_diabetic"] = float(sensitivity)

    # Specificity / True Negative Rate (Recall of Healthy class)
    specificity = tn / (tn + fp) if (tn + fp) > 0 else 0.0
    metrics["specificity"] = float(specificity)

    # Precision / Positive Predictive Value
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    metrics["precision"] = float(precision)
    metrics["precision_diabetic"] = float(precision)

    # Negative Predictive Value (NPV)
    npv = tn / (tn + fn) if (tn + fn) > 0 else 0.0
    metrics["npv"] = float(npv)

    # Raw counts
    metrics["tp"] = float(tp)
    metrics["fp"] = float(fp)
    metrics["tn"] = float(tn)
    metrics["fn"] = float(fn)

    # Probability-based metrics (ROC-AUC & Brier Score)
    if y_prob is not None:
        if y_prob.ndim == 2 and y_prob.shape[1] == 2:
            prob_pos = y_prob[:, 1]
        else:
            prob_pos = y_prob.ravel()

        try:
            metrics["roc_auc"] = float(roc_auc_score(y_true, prob_pos))
        except Exception:
            metrics["roc_auc"] = 0.5

        try:
            metrics["brier_score"] = float(brier_score_loss(y_true, prob_pos))
        except Exception:
            metrics["brier_score"] = 0.0
    else:
        metrics["roc_auc"] = 0.5
        metrics["brier_score"] = 0.0

    return metrics


def print_confusion_matrix(y_true: np.ndarray, y_pred: np.ndarray):
    """Print an ASCII confusion matrix formatted for clinical interpretation."""
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    print("                 Predicted Healthy   Predicted Diabetic")
    print(f"  Actual Healthy    {cm[0, 0]:>12}        {cm[0, 1]:>14}  (TN, FP)")
    print(f"  Actual Diabetic   {cm[1, 0]:>12}        {cm[1, 1]:>14}  (FN, TP)")
    print()


def print_clinical_report(metrics: Dict[str, float], prefix: str = "  "):
    """Format and display medical metrics."""
    print(f"{prefix}Accuracy:       {metrics.get('accuracy', 0.0):.4f} (Overall Correct)")
    print(f"{prefix}Sensitivity:    {metrics.get('sensitivity', 0.0):.4f} (Recall on Diabetics - Triage Safety)")
    print(f"{prefix}Specificity:    {metrics.get('specificity', 0.0):.4f} (Avoid False Alarms on Healthy)")
    print(f"{prefix}Precision:      {metrics.get('precision', 0.0):.4f} (Positive Predictive Value)")
    print(f"{prefix}Macro F1:       {metrics.get('macro_f1', 0.0):.4f}")
    print(f"{prefix}Diabetic F1:    {metrics.get('f1_diabetic', 0.0):.4f}")
    print(f"{prefix}ROC-AUC:        {metrics.get('roc_auc', 0.0):.4f}")


def log_metrics_to_csv(
    metrics: Dict[str, float],
    round_num: int,
    log_path: str = "./logs/server_metrics.csv",
):
    """Append round evaluation metrics to a CSV file."""
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    file_exists = os.path.exists(log_path)

    fieldnames = ["timestamp", "round"] + sorted(metrics.keys())

    with open(log_path, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()

        row = {"timestamp": datetime.now().isoformat(), "round": round_num}
        row.update(metrics)
        writer.writerow(row)


@torch.no_grad()
def evaluate_model(
    model: torch.nn.Module,
    data_loader: torch.utils.data.DataLoader,
    criterion: torch.nn.Module,
    device: torch.device = torch.device("cpu"),
) -> Tuple[float, Dict[str, float]]:
    """
    Evaluate PyTorch model on a DataLoader, returning loss and clinical metrics.
    """
    model.eval()
    total_loss = 0.0
    all_preds = []
    all_labels = []
    all_probs = []

    for features, labels in data_loader:
        features, labels = features.to(device), labels.to(device)
        logits = model(features)
        loss = criterion(logits, labels)
        total_loss += loss.item() * len(labels)

        probs = torch.softmax(logits, dim=1).cpu().numpy()
        preds = logits.argmax(dim=1).cpu().numpy()

        all_probs.extend(probs)
        all_preds.extend(preds)
        all_labels.extend(labels.cpu().numpy())

    total_samples = len(all_labels)
    avg_loss = total_loss / total_samples if total_samples > 0 else 0.0

    y_true = np.array(all_labels)
    y_pred = np.array(all_preds)
    y_prob = np.array(all_probs)

    metrics = compute_clinical_metrics(y_true, y_pred, y_prob)
    metrics["loss"] = avg_loss

    return avg_loss, metrics
