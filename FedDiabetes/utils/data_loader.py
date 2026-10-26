"""
Data loading, clinical preprocessing, and non-IID partitioning for Pima Indian Diabetes dataset.

Features:
    1. Pregnancies
    2. Glucose (mg/dL) - 0 indicates missing measurement
    3. BloodPressure (mm Hg) - 0 indicates missing measurement
    4. SkinThickness (mm) - 0 indicates missing measurement
    5. Insulin (mu U/ml) - 0 indicates missing measurement
    6. BMI (kg/m^2) - 0 indicates missing measurement
    7. DiabetesPedigreeFunction
    8. Age (years)
Target:
    Outcome (0: Non-Diabetic, 1: Diabetic)
"""

import json
import os
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
import torch
from torch.utils.data import DataLoader, Dataset

FEATURE_NAMES = [
    "Pregnancies",
    "Glucose",
    "BloodPressure",
    "SkinThickness",
    "Insulin",
    "BMI",
    "DiabetesPedigreeFunction",
    "Age",
]

ZERO_IMPUTE_COLS = ["Glucose", "BloodPressure", "SkinThickness", "Insulin", "BMI"]
CLASS_SHORT = ["Non-Diabetic", "Diabetic"]


class DiabetesDataset(Dataset):
    """PyTorch Dataset for clinical diabetes tabular records."""

    def __init__(self, features: np.ndarray, labels: np.ndarray):
        """
        Args:
            features: numpy array of shape (N, 8)
            labels: numpy array of shape (N,) with integer targets (0 or 1)
        """
        self.features = torch.FloatTensor(features)  # (N, 8)
        self.labels = torch.LongTensor(labels.astype(np.int64))  # (N,)

    def __len__(self) -> int:
        return len(self.labels)

    def __getitem__(self, idx: int) -> Tuple[torch.Tensor, torch.Tensor]:
        return self.features[idx], self.labels[idx]


def clean_and_impute_diabetes_df(
    df: pd.DataFrame, medians: Optional[Dict[str, float]] = None
) -> Tuple[pd.DataFrame, Dict[str, float]]:
    """
    Replace biologically impossible zeros (Glucose, BP, Skin, Insulin, BMI)
    with column medians to avoid distortion from missing clinical recordings.

    Args:
        df: Input DataFrame containing diabetes features
        medians: Precomputed medians (for validation/test data). If None, calculated from df.

    Returns:
        (cleaned_df, medians_dict)
    """
    df_clean = df.copy()
    computed_medians = {}

    for col in ZERO_IMPUTE_COLS:
        if col in df_clean.columns:
            if medians is not None and col in medians:
                col_median = medians[col]
            else:
                # Compute median only from positive, valid clinical measurements
                valid_vals = df_clean.loc[df_clean[col] > 0, col]
                col_median = float(valid_vals.median() if len(valid_vals) > 0 else 0.0)
            computed_medians[col] = col_median
            df_clean[col] = df_clean[col].replace(0, col_median)

    return df_clean, computed_medians


def load_diabetes_csv(
    csv_path: str,
    test_split: float = 0.2,
    seed: int = 42,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, Dict]:
    """
    Load raw diabetes CSV, clean biological zeros, standardize features,
    and return train/test splits alongside the scaler transformation parameters.

    Returns:
        X_train, y_train, X_test, y_test, scaler_params
    """
    if not os.path.exists(csv_path):
        raise FileNotFoundError(
            f"Diabetes dataset not found at {csv_path}.\n"
            f"Please verify that 'diabetes.csv' is present."
        )

    df = pd.read_csv(csv_path)
    print(f"[DataLoader] Loaded dataset from {csv_path}: {df.shape[0]} rows, {df.shape[1]} columns")

    # Verify column presence
    target_col = "Outcome"
    if target_col not in df.columns:
        raise ValueError(f"Target column '{target_col}' not found in {csv_path}")

    # Split train and test before imputation and scaling to prevent data leakage
    train_df, test_df = train_test_split(
        df, test_size=test_split, random_state=seed, stratify=df[target_col]
    )

    # Impute missing values using train medians
    train_df_clean, medians = clean_and_impute_diabetes_df(train_df)
    test_df_clean, _ = clean_and_impute_diabetes_df(test_df, medians=medians)

    X_train_raw = train_df_clean[FEATURE_NAMES].values.astype(np.float32)
    y_train = train_df_clean[target_col].values.astype(np.int64)

    X_test_raw = test_df_clean[FEATURE_NAMES].values.astype(np.float32)
    y_test = test_df_clean[target_col].values.astype(np.int64)

    # Fit scaler on training features only
    scaler = StandardScaler()
    X_train = scaler.fit_transform(X_train_raw).astype(np.float32)
    X_test = scaler.transform(X_test_raw).astype(np.float32)

    # Package scaler and imputation metadata for realtime inference
    scaler_params = {
        "feature_names": FEATURE_NAMES,
        "medians": medians,
        "mean": scaler.mean_.tolist(),
        "scale": scaler.scale_.tolist(),
    }

    print(f"  Training samples:   {len(y_train)} (Non-Diabetic: {(y_train == 0).sum()}, Diabetic: {(y_train == 1).sum()})")
    print(f"  Test samples (DS2): {len(y_test)} (Non-Diabetic: {(y_test == 0).sum()}, Diabetic: {(y_test == 1).sum()})")

    return X_train, y_train, X_test, y_test, scaler_params


def print_class_distribution(label: str, y: np.ndarray):
    """Print readable class distribution summary."""
    unique, counts = np.unique(y, return_counts=True)
    total = len(y)
    dist = ", ".join(
        f"{CLASS_SHORT[int(c)]}: {n} ({100*n/total:.1f}%)"
        for c, n in zip(unique, counts)
    )
    print(f"{label}: {dist}")


def dirichlet_partition(
    X: np.ndarray,
    y: np.ndarray,
    num_clients: int,
    alpha: float = 0.5,
    seed: int = 42,
) -> List[Dict[str, np.ndarray]]:
    """
    Partition training samples across N clinical hospital nodes using Dirichlet distribution.

    Args:
        X: Feature matrix (N, 8)
        y: Ground truth targets (N,)
        num_clients: Number of participating FL nodes
        alpha: Dirichlet concentration parameter (lower = higher clinical heterogeneity)
        seed: Random seed

    Returns:
        List of dicts: [{"X": X_client, "y": y_client}, ...]
    """
    rng = np.random.default_rng(seed)
    num_classes = 2

    client_indices = [[] for _ in range(num_clients)]

    for c in range(num_classes):
        class_indices = np.where(y == c)[0]
        rng.shuffle(class_indices)

        # Draw Dirichlet proportions
        proportions = rng.dirichlet(np.repeat(alpha, num_clients))
        proportions = proportions / proportions.sum()

        splits = (proportions * len(class_indices)).astype(int)
        remainder = len(class_indices) - splits.sum()
        splits[np.argmax(splits)] += remainder

        start = 0
        for client_id in range(num_clients):
            end = start + splits[client_id]
            client_indices[client_id].extend(class_indices[start:end].tolist())
            start = end

    client_data = []
    for client_id in range(num_clients):
        indices = np.array(client_indices[client_id])
        rng.shuffle(indices)
        client_data.append({"X": X[indices], "y": y[indices]})

    return client_data


def compute_class_weights(y: np.ndarray) -> torch.Tensor:
    """
    Compute inverse-frequency class weights for focal loss or cross-entropy.
    """
    unique, counts = np.unique(y, return_counts=True)
    num_classes = 2
    weights = np.ones(num_classes, dtype=np.float32)

    for c, count in zip(unique, counts):
        weights[int(c)] = len(y) / (num_classes * count)

    # Normalize so min weight is 1.0
    weights = weights / weights.min()
    return torch.FloatTensor(weights)


def load_client_data(
    client_id: int,
    data_dir: str = "./data",
    batch_size: int = 32,
    val_split: float = 0.2,
) -> Tuple[DataLoader, DataLoader, torch.Tensor]:
    """
    Load a local client hospital partition and return train/validation DataLoaders.

    Args:
        client_id: Client identifier (1-indexed)
        data_dir: Base data directory
        batch_size: Training batch size
        val_split: Validation split ratio

    Returns:
        (train_loader, val_loader, class_weights)
    """
    client_dir = os.path.join(data_dir, f"client{client_id}")
    X_path = os.path.join(client_dir, "X.npy")
    y_path = os.path.join(client_dir, "y.npy")

    if not os.path.exists(X_path) or not os.path.exists(y_path):
        raise FileNotFoundError(
            f"Client {client_id} data not found at {client_dir}/.\n"
            f"Please run 'python utils/prepare_data.py' first to generate partitions."
        )

    X = np.load(X_path)
    y = np.load(y_path)

    print(f"[Hospital Node {client_id}] Loaded {len(y)} local patient records")
    print_class_distribution(f"[Hospital Node {client_id}] Local Distribution", y)

    class_weights = compute_class_weights(y)

    # Deterministic split per client
    rng = np.random.default_rng(seed=client_id * 100)
    perm = rng.permutation(len(y))
    X, y = X[perm], y[perm]

    n_val = max(1, int(len(y) * val_split))
    n_train = len(y) - n_val

    X_train, y_train = X[:n_train], y[:n_train]
    X_val, y_val = X[n_train:], y[n_train:]

    train_dataset = DiabetesDataset(X_train, y_train)
    val_dataset = DiabetesDataset(X_val, y_val)

    train_loader = DataLoader(train_dataset, batch_size=batch_size, shuffle=True, drop_last=False)
    val_loader = DataLoader(val_dataset, batch_size=batch_size, shuffle=False)

    return train_loader, val_loader, class_weights


def load_test_data(
    data_dir: str = "./data/test",
    batch_size: int = 64,
) -> DataLoader:
    """
    Load centralized held-out test dataset for server-side global evaluation.
    """
    X_path = os.path.join(data_dir, "X_test.npy")
    y_path = os.path.join(data_dir, "y_test.npy")

    if not os.path.exists(X_path) or not os.path.exists(y_path):
        raise FileNotFoundError(
            f"Centralized test data not found at {data_dir}/.\n"
            f"Please run 'python utils/prepare_data.py' first."
        )

    X_test = np.load(X_path)
    y_test = np.load(y_path)

    print(f"[Server] Centralized test set loaded: {len(y_test)} patients")
    print_class_distribution("[Server] Test Distribution", y_test)

    test_dataset = DiabetesDataset(X_test, y_test)
    test_loader = DataLoader(test_dataset, batch_size=batch_size, shuffle=False)
    return test_loader
