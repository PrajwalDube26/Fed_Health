"""
FedDiabetes Utility Modules: Data Loading, Preprocessing, and Clinical Metrics
"""

from .data_loader import (
    DiabetesDataset,
    load_diabetes_csv,
    dirichlet_partition,
    load_client_data,
    load_test_data,
    compute_class_weights,
)
from .metrics import (
    compute_clinical_metrics,
    evaluate_model,
    print_confusion_matrix,
    print_clinical_report,
    log_metrics_to_csv,
)
from .runtime import load_config, resolve_tls_enabled

__all__ = [
    "DiabetesDataset",
    "load_diabetes_csv",
    "dirichlet_partition",
    "load_client_data",
    "load_test_data",
    "compute_class_weights",
    "compute_clinical_metrics",
    "evaluate_model",
    "print_confusion_matrix",
    "print_clinical_report",
    "log_metrics_to_csv",
    "load_config",
    "resolve_tls_enabled",
]
