"""
FedDiabetes — Federated Learning Server for Clinical Diabetes Prediction

Central aggregation server that:
    1. Initializes the global Tabular Residual Neural Network (DiabetesNet)
    2. Coordinates federated communication rounds with clinical hospital nodes
    3. Aggregates locally trained model weights using Federated Averaging (FedAvg)
    4. Evaluates the global model on the centralized held-out test set
    5. Saves per-round checkpoints and the optimal best model (ranked by ROC-AUC and Macro-F1)
    6. Logs all clinical metrics to CSV for visualization in the monitoring dashboard

Usage:
    python server.py
    python server.py --rounds 30 --min-clients 3
    python server.py --server-address 0.0.0.0:8081
"""

import argparse
import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import flwr as fl
from flwr.common import NDArrays, Scalar
import numpy as np
import torch
import yaml

from models.diabetes_net import DiabetesNet
from models.losses import FocalLoss
from utils.data_loader import load_test_data
from utils.metrics import (
    evaluate_model,
    log_metrics_to_csv,
    print_clinical_report,
    print_confusion_matrix,
)
from utils.runtime import load_config, resolve_tls_enabled


def get_model(cfg: dict) -> DiabetesNet:
    """Initialize the global DiabetesNet model."""
    model_cfg = cfg.get("model", {})
    return DiabetesNet(
        input_dim=model_cfg.get("input_dim", 8),
        hidden_dim=model_cfg.get("hidden_dims", [64, 64, 32])[0],
        num_classes=model_cfg.get("num_classes", 2),
        dropout=model_cfg.get("dropout", 0.2),
    )


def get_initial_parameters(model: DiabetesNet) -> fl.common.Parameters:
    """Extract model parameters as Flower Parameters object."""
    weights = [val.cpu().numpy() for _, val in model.state_dict().items()]
    return fl.common.ndarrays_to_parameters(weights)


def _cleanup_checkpoints(checkpoints_dir: str, keep_last: int = 5):
    """Remove older round checkpoints, keeping only the most recent N plus the best model."""
    round_files = sorted(
        [f for f in os.listdir(checkpoints_dir) if f.startswith("global_model_round_")]
    )
    for old_file in round_files[:-keep_last]:
        try:
            os.remove(os.path.join(checkpoints_dir, old_file))
        except OSError:
            pass


def create_evaluate_fn(
    model: DiabetesNet,
    test_loader,
    checkpoints_dir: str,
    logs_dir: str,
    class_weights: Optional[torch.Tensor] = None,
    focal_gamma: float = 2.0,
):
    """
    Construct the server-side evaluation closure.
    Evaluates the aggregated global model on the centralized test set after every round.
    """
    best_score = 0.0  # Combined score of ROC-AUC and Macro-F1
    criterion = FocalLoss(gamma=focal_gamma, alpha=class_weights)

    os.makedirs(checkpoints_dir, exist_ok=True)
    os.makedirs(logs_dir, exist_ok=True)

    def evaluate_fn(
        server_round: int,
        parameters: NDArrays,
        config: Dict[str, Scalar],
    ) -> Optional[Tuple[float, Dict[str, Scalar]]]:
        nonlocal best_score

        # Update global model with aggregated parameters
        params_dict = zip(model.state_dict().keys(), parameters)
        state_dict = {k: torch.tensor(v, dtype=torch.float32) for k, v in params_dict}
        model.load_state_dict(state_dict, strict=True)

        # Evaluate on centralized test set
        loss, metrics = evaluate_model(model, test_loader, criterion)

        print(f"\n{'='*65}")
        print(f" [Server] Round {server_round:02d} — Global Diabetes Model Evaluation")
        print(f"{'='*65}")
        print_clinical_report(metrics, prefix="  ")

        # Print detailed confusion matrix periodically
        if server_round % 5 == 0 or server_round == 1:
            all_preds, all_labels = [], []
            model.eval()
            with torch.no_grad():
                for feats, labels in test_loader:
                    outputs = model(feats)
                    all_preds.extend(outputs.argmax(dim=1).numpy())
                    all_labels.extend(labels.numpy())
            print("  Confusion Matrix:")
            print_confusion_matrix(np.array(all_labels), np.array(all_preds))

        # Log metrics to CSV
        log_metrics_to_csv(
            metrics,
            server_round,
            log_path=os.path.join(logs_dir, "server_metrics.csv"),
        )

        # Save round checkpoint
        ckpt_path = os.path.join(checkpoints_dir, f"global_model_round_{server_round:03d}.pt")
        torch.save(model.state_dict(), ckpt_path)

        # Combined metric for medical classification: 0.6 * ROC-AUC + 0.4 * Macro-F1
        eval_score = 0.6 * metrics.get("roc_auc", 0.0) + 0.4 * metrics.get("macro_f1", 0.0)

        if eval_score > best_score:
            best_score = eval_score
            best_path = os.path.join(checkpoints_dir, "global_model_best.pt")
            torch.save(model.state_dict(), best_path)
            print(f"  [BEST] New Best Global Model Saved! [ROC-AUC: {metrics['roc_auc']:.4f}, Macro-F1: {metrics['macro_f1']:.4f}]")

        _cleanup_checkpoints(checkpoints_dir, keep_last=5)
        return float(loss), {k: float(v) for k, v in metrics.items()}

    return evaluate_fn


def fit_config_fn(server_round: int) -> Dict[str, Scalar]:
    """Supply dynamic hyperparameter configuration to clients per round."""
    config: Dict[str, Scalar] = {
        "local_epochs": 5,
        "server_round": server_round,
    }
    # Dynamic learning rate decay
    if server_round <= 5:
        config["learning_rate"] = 0.001
    elif server_round <= 15:
        config["learning_rate"] = 0.0008
    else:
        config["learning_rate"] = 0.0004
    return config


def fit_metrics_aggregation_fn(metrics: List[Tuple[int, Dict[str, Scalar]]]) -> Dict[str, Scalar]:
    """Aggregate training metrics from all hospital clients (sample-weighted average)."""
    total_samples = sum(num_samples for num_samples, _ in metrics)
    if total_samples == 0:
        return {}

    aggregated: Dict[str, Scalar] = {}
    for key in ["train_loss", "train_accuracy"]:
        weighted = sum(n * m.get(key, 0.0) for n, m in metrics)
        aggregated[key] = float(weighted / total_samples)

    print(f"  [Server Aggregation] Fit Loss: {aggregated.get('train_loss', 0):.4f} | "
          f"Fit Accuracy: {aggregated.get('train_accuracy', 0):.4f}")
    return aggregated


def evaluate_metrics_aggregation_fn(metrics: List[Tuple[int, Dict[str, Scalar]]]) -> Dict[str, Scalar]:
    """Aggregate local validation metrics from clients."""
    total_samples = sum(num_samples for num_samples, _ in metrics)
    if total_samples == 0:
        return {}

    aggregated: Dict[str, Scalar] = {}
    for key in ["accuracy", "macro_f1", "sensitivity", "specificity"]:
        weighted = sum(n * m.get(key, 0.0) for n, m in metrics)
        aggregated[f"client_avg_{key}"] = float(weighted / total_samples)
    return aggregated


def main():
    parser = argparse.ArgumentParser(description="FedDiabetes FL Server")
    parser.add_argument("--rounds", type=int, default=None, help="Number of FL rounds (overrides config)")
    parser.add_argument("--min-clients", type=int, default=None, help="Minimum clients required to start training")
    parser.add_argument("--server-address", type=str, default=None, help="gRPC server bind address (e.g. 0.0.0.0:8081)")
    parser.add_argument("--no-tls", action="store_true", help="Disable TLS even if enabled in config")
    parser.add_argument("--config", type=str, default="config.yaml", help="Path to config file")
    args = parser.parse_args()

    cfg = load_config(args.config)
    fed_cfg = cfg.get("federated", {})
    train_cfg = cfg.get("training", {})
    data_cfg = cfg.get("data", {})
    paths_cfg = cfg.get("paths", {})
    tls_cfg = cfg.get("tls", {})

    num_rounds = args.rounds or fed_cfg.get("num_rounds", 30)
    min_clients = args.min_clients or fed_cfg.get("min_clients", 3)
    server_address = (
        args.server_address
        or os.environ.get("SERVER_BIND_ADDRESS")
        or fed_cfg.get("server_bind_address")
        or fed_cfg.get("server_address", "0.0.0.0:8081")
    )
    fraction_fit = fed_cfg.get("fraction_fit", 1.0)
    fraction_evaluate = fed_cfg.get("fraction_evaluate", 1.0)
    checkpoints_dir = paths_cfg.get("checkpoints_dir", "./checkpoints")
    logs_dir = paths_cfg.get("logs_dir", "./logs")
    test_data_dir = data_cfg.get("test_data_dir", "./data/test")
    focal_gamma = train_cfg.get("focal_loss_gamma", 2.0)

    print("=" * 65)
    print(" FedDiabetes — Central Federated Learning Server")
    print(f" Address: {server_address}")
    print(f" Total Rounds: {num_rounds} | Min Participating Clients: {min_clients}")
    print("=" * 65)

    # Global model initialization
    model = get_model(cfg)
    print(f"[Server] Global Tabular ResNet parameters: {model.count_parameters():,}")

    # Central test set loading
    test_loader = load_test_data(data_dir=test_data_dir)

    # Class weights for focal loss
    class_weights_list = train_cfg.get("class_weights", [1.0, 1.865])
    class_weights = torch.FloatTensor(class_weights_list)

    # Evaluation closure
    evaluate_fn = create_evaluate_fn(
        model=model,
        test_loader=test_loader,
        checkpoints_dir=checkpoints_dir,
        logs_dir=logs_dir,
        class_weights=class_weights,
        focal_gamma=focal_gamma,
    )

    # Federated Averaging Strategy
    strategy = fl.server.strategy.FedAvg(
        fraction_fit=fraction_fit,
        fraction_evaluate=fraction_evaluate,
        min_fit_clients=min_clients,
        min_evaluate_clients=min_clients,
        min_available_clients=min_clients,
        evaluate_fn=evaluate_fn,
        on_fit_config_fn=fit_config_fn,
        fit_metrics_aggregation_fn=fit_metrics_aggregation_fn,
        evaluate_metrics_aggregation_fn=evaluate_metrics_aggregation_fn,
        initial_parameters=get_initial_parameters(model),
    )

    # TLS security certificates
    certificates = None
    if resolve_tls_enabled(cfg, no_tls=args.no_tls):
        ca_path = tls_cfg.get("ca_cert", "./certificates/ca.pem")
        cert_path = tls_cfg.get("server_cert", "./certificates/server.pem")
        key_path = tls_cfg.get("server_key", "./certificates/server.key")
        missing = [p for p in (ca_path, cert_path, key_path) if not os.path.exists(p)]
        if missing:
            raise FileNotFoundError(
                "TLS is enabled, but certificate file(s) are missing: "
                + ", ".join(missing)
                + ". Run 'bash certificates/generate_certs.sh <AWS_PUBLIC_IP>' on the server, "
                "or pass --no-tls / set TLS_ENABLED=false."
            )
        certificates = (
            Path(ca_path).read_bytes(),
            Path(cert_path).read_bytes(),
            Path(key_path).read_bytes(),
        )
        print("[Server] TLS encryption active.")
    else:
        print("[Server] TLS disabled (insecure gRPC).")

    print(f"\n[Server] Listening on {server_address}...")
    print(f"[Server] Awaiting {min_clients} hospital client nodes to connect before Round 1 begins...\n")

    fl.server.start_server(
        server_address=server_address,
        config=fl.server.ServerConfig(num_rounds=num_rounds),
        strategy=strategy,
        certificates=certificates,
    )

    print("\n" + "=" * 65)
    print(" [Server] Federated Diabetes Training Successfully Completed!")
    print(f" Best model checkpoint saved to: {checkpoints_dir}/global_model_best.pt")
    print(f" Metrics CSV logged to: {logs_dir}/server_metrics.csv")
    print("=" * 65 + "\n")


if __name__ == "__main__":
    main()
