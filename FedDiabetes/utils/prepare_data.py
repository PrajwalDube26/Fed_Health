"""
Data preparation script for FedDiabetes.

Reads diabetes.csv, cleans clinical zero-values (imputing biological missing measurements),
fits normalization scaler on training partition, creates Dirichlet non-IID partitions for
FL hospital nodes, and saves client arrays alongside a centralized test set.

Usage:
    python utils/prepare_data.py
    python utils/prepare_data.py --num-clients 3 --alpha 0.5
    python utils/prepare_data.py --data-source ../diabetes.csv
    python utils/prepare_data.py --synthetic
"""

import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

# Add FedDiabetes root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.data_loader import (
    CLASS_SHORT,
    FEATURE_NAMES,
    clean_and_impute_diabetes_df,
    dirichlet_partition,
    load_diabetes_csv,
    print_class_distribution,
)


def generate_synthetic_diabetes_data(n_samples: int = 768) -> pd.DataFrame:
    """Generate realistic synthetic clinical diabetes dataset for pipeline testing."""
    rng = np.random.default_rng(42)
    pregnancies = rng.integers(0, 15, size=n_samples)
    glucose = rng.normal(120, 30, size=n_samples).clip(50, 220)
    bp = rng.normal(70, 12, size=n_samples).clip(40, 130)
    skin = rng.normal(25, 10, size=n_samples).clip(5, 60)
    insulin = rng.exponential(80, size=n_samples).clip(10, 600)
    bmi = rng.normal(32, 6, size=n_samples).clip(18, 55)
    dpf = rng.exponential(0.4, size=n_samples).clip(0.08, 2.5)
    age = rng.integers(21, 75, size=n_samples)

    # Risk score approximation for realistic label distribution
    risk = (
        0.03 * (glucose - 100)
        + 0.05 * (bmi - 25)
        + 0.03 * (age - 30)
        + 0.8 * dpf
        + rng.normal(0, 0.8, size=n_samples)
    )
    outcome = (risk > 1.2).astype(int)

    df = pd.DataFrame({
        "Pregnancies": pregnancies,
        "Glucose": glucose,
        "BloodPressure": bp,
        "SkinThickness": skin,
        "Insulin": insulin,
        "BMI": bmi,
        "DiabetesPedigreeFunction": dpf,
        "Age": age,
        "Outcome": outcome,
    })
    return df


def prepare_data(
    data_source: str = "../diabetes.csv",
    output_dir: str = "./data",
    num_clients: int = 3,
    alpha: float = 0.5,
    test_split: float = 0.2,
    seed: int = 42,
    synthetic: bool = False,
) -> bool:
    """
    Run full data preparation and partitioning pipeline.
    """
    print("=" * 65)
    print(" FedDiabetes — Federated Clinical Data Preparation")
    print(f" Clients: {num_clients} | Dirichlet alpha: {alpha} | Test Split: {test_split}")
    print("=" * 65)

    os.makedirs(output_dir, exist_ok=True)

    # Resolve CSV location if default doesn't exist
    if not synthetic:
        candidates = [
            data_source,
            os.path.join(output_dir, "diabetes.csv"),
            "../diabetes.csv",
            "diabetes.csv",
            os.path.join(os.path.dirname(__file__), "..", "..", "diabetes.csv"),
            os.path.join(os.path.dirname(__file__), "..", "diabetes.csv"),
        ]
        resolved_source = None
        for candidate in candidates:
            if os.path.exists(candidate):
                resolved_source = candidate
                break

        if resolved_source is None:
            print(f"[ERROR] Could not locate diabetes.csv in candidates: {candidates}")
            print("Tip: Run with --synthetic to generate synthetic clinical records for testing.")
            return False
        data_source = resolved_source
        print(f"[Step 1] Loading clinical records from: {os.path.abspath(data_source)}")

        try:
            X_train, y_train, X_test, y_test, scaler_params = load_diabetes_csv(
                csv_path=data_source, test_split=test_split, seed=seed
            )
        except Exception as e:
            print(f"[ERROR] Failed to load dataset: {e}")
            return False
    else:
        print("[Step 1] Generating synthetic clinical diabetes dataset...")
        df_syn = generate_synthetic_diabetes_data(768)
        syn_csv = os.path.join(output_dir, "synthetic_diabetes.csv")
        df_syn.to_csv(syn_csv, index=False)
        X_train, y_train, X_test, y_test, scaler_params = load_diabetes_csv(
            csv_path=syn_csv, test_split=test_split, seed=seed
        )

    # Save scaler parameters for realtime inference
    scaler_file = os.path.join(output_dir, "scaler_params.json")
    with open(scaler_file, "w") as f:
        json.dump(scaler_params, f, indent=2)
    print(f"[Step 2] Saved clinical preprocessing scaler to: {scaler_file}")

    # Partition training set across FL client nodes
    print(f"\n[Step 3] Partitioning training set across {num_clients} hospital nodes (Dirichlet alpha={alpha})...")
    client_partitions = dirichlet_partition(
        X=X_train, y=y_train, num_clients=num_clients, alpha=alpha, seed=seed
    )

    client_summaries = []
    print("\n" + "-" * 55)
    print(" Hospital Node Partition Summary:")
    print("-" * 55)

    hospital_names = [
        "Apollo Endocrinology & Diabetes Center",
        "Metro Family Health Center",
        "Fortis Community Metabolic Clinic",
        "City Care Hospital",
        "Apex Memorial Clinic",
    ]

    for i, part in enumerate(client_partitions):
        client_id = i + 1
        h_name = hospital_names[i] if i < len(hospital_names) else f"Hospital Node {client_id}"
        n_samples = len(part["y"])
        n_non_diab = int((part["y"] == 0).sum())
        n_diab = int((part["y"] == 1).sum())

        client_dir = os.path.join(output_dir, f"client{client_id}")
        os.makedirs(client_dir, exist_ok=True)

        np.save(os.path.join(client_dir, "X.npy"), part["X"])
        np.save(os.path.join(client_dir, "y.npy"), part["y"])

        summary = {
            "client_id": client_id,
            "hospital_name": h_name,
            "total_samples": n_samples,
            "non_diabetic": n_non_diab,
            "diabetic": n_diab,
            "diabetic_ratio": round(n_diab / n_samples, 4) if n_samples > 0 else 0.0,
        }
        client_summaries.append(summary)

        print(f"  Node {client_id}: {h_name}")
        print(f"    Total Patients: {n_samples:>4} | Healthy: {n_non_diab:>3} | Diabetic: {n_diab:>3} ({summary['diabetic_ratio']*100:.1f}%)")
        print(f"    Saved partition to: {client_dir}/")

    print("-" * 55)

    # Save centralized test set
    test_dir = os.path.join(output_dir, "test")
    os.makedirs(test_dir, exist_ok=True)
    np.save(os.path.join(test_dir, "X_test.npy"), X_test)
    np.save(os.path.join(test_dir, "y_test.npy"), y_test)
    print(f"\n[Step 4] Saved centralized test set ({len(y_test)} patients) to: {test_dir}/")

    # Save summary metadata for monitoring server and dashboard
    summary_path = os.path.join(output_dir, "client_summary.json")
    with open(summary_path, "w") as f:
        json.dump({
            "num_clients": num_clients,
            "dirichlet_alpha": alpha,
            "total_train_samples": len(y_train),
            "total_test_samples": len(y_test),
            "clients": client_summaries,
        }, f, indent=2)
    print(f"[Step 5] Hospital node metadata written to: {summary_path}")

    print("\n" + "=" * 65)
    print(" [SUCCESS] FedDiabetes dataset preparation completed!")
    print(" You can now launch server.py and client.py instances.")
    print("=" * 65 + "\n")
    return True


def main():
    parser = argparse.ArgumentParser(description="FedDiabetes Data Preparation")
    parser.add_argument(
        "--data-source",
        type=str,
        default="../diabetes.csv",
        help="Path to raw diabetes.csv dataset",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="./data",
        help="Target directory to write partitions and test set",
    )
    parser.add_argument(
        "--num-clients",
        type=int,
        default=3,
        help="Number of federated client partitions",
    )
    parser.add_argument(
        "--alpha",
        type=float,
        default=0.5,
        help="Dirichlet non-IID concentration parameter (lower = more heterogeneous)",
    )
    parser.add_argument(
        "--test-split",
        type=float,
        default=0.2,
        help="Fraction of dataset reserved for centralized testing (default: 0.2)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for partitioning",
    )
    parser.add_argument(
        "--synthetic",
        action="store_true",
        help="Generate synthetic records instead of loading CSV",
    )
    args = parser.parse_args()

    success = prepare_data(
        data_source=args.data_source,
        output_dir=args.output_dir,
        num_clients=args.num_clients,
        alpha=args.alpha,
        test_split=args.test_split,
        seed=args.seed,
        synthetic=args.synthetic,
    )
    if not success:
        sys.exit(1)


if __name__ == "__main__":
    main()
