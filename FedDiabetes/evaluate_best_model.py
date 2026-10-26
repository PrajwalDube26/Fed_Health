"""
Evaluate the best global FedDiabetes model on the held-out clinical test cohort.

Generates an objective clinical report:
    - Loss & Accuracy
    - Sensitivity (Diabetic recall / Screening safety)
    - Specificity (Correct identification of healthy controls)
    - Precision & Macro-F1
    - ROC-AUC
    - Detailed Confusion Matrix

Usage:
    python evaluate_best_model.py
"""

import os
from pathlib import Path
import numpy as np
import torch
from torch.utils.data import DataLoader

from models.diabetes_net import DiabetesNet
from utils.data_loader import DiabetesDataset
from utils.metrics import (
    evaluate_model,
    print_clinical_report,
    print_confusion_matrix,
)

ROOT = Path(__file__).resolve().parent
CHECKPOINT = ROOT / "checkpoints" / "global_model_best.pt"
TEST_DIR = ROOT / "data" / "test"


def main():
    if not CHECKPOINT.exists():
        print(f"[ERROR] Best model checkpoint not found at: {CHECKPOINT}")
        print("Please train the federated model first by running server.py and client.py nodes.")
        return

    X_path = TEST_DIR / "X_test.npy"
    y_path = TEST_DIR / "y_test.npy"

    if not X_path.exists() or not y_path.exists():
        print(f"[ERROR] Centralized test data not found in: {TEST_DIR}")
        print("Please run 'python utils/prepare_data.py' to generate test partitions.")
        return

    print("=" * 65)
    print(" FedDiabetes — Final Evaluation on Held-Out Test Cohort")
    print("=" * 65)

    X_test = np.load(X_path)
    y_test = np.load(y_path)
    print(f"[Info] Test Patients: {len(y_test)} (Healthy: {(y_test == 0).sum()}, Diabetic: {(y_test == 1).sum()})")

    dataset = DiabetesDataset(X_test, y_test)
    test_loader = DataLoader(dataset, batch_size=64, shuffle=False)

    # Initialize model and load trained federated checkpoint
    model = DiabetesNet(input_dim=8, hidden_dim=64, num_classes=2)
    state_dict = torch.load(CHECKPOINT, map_location="cpu", weights_only=True)
    model.load_state_dict(state_dict)

    # Standard Cross-Entropy loss for unweighted reporting
    criterion = torch.nn.CrossEntropyLoss()
    loss, metrics = evaluate_model(model, test_loader, criterion)

    print("\n[Clinical Diagnostic Metrics]")
    print_clinical_report(metrics, prefix="  ")

    print("\n[Confusion Matrix]")
    all_preds, all_labels = [], []
    model.eval()
    with torch.no_grad():
        for feats, labels in test_loader:
            outputs = model(feats)
            preds = outputs.argmax(dim=1).numpy()
            all_preds.extend(preds)
            all_labels.extend(labels.numpy())

    print_confusion_matrix(np.array(all_labels), np.array(all_preds))

    print("=" * 65)
    print(f" Summary: Best Model achieved {metrics['accuracy']*100:.2f}% Accuracy and {metrics['roc_auc']:.4f} ROC-AUC.")
    print(" Complete validation results ready for academic presentation.")
    print("=" * 65 + "\n")


if __name__ == "__main__":
    main()
