"""
FedDiabetes — Federated Learning Client for Clinical Diabetes Diagnosis

Each client represents a hospital or outpatient clinic node. It:
    1. Loads its local patient records partition (features: glucose, BMI, BP, insulin, etc.)
    2. Trains a deep Tabular Residual Network locally using Focal Loss
    3. Communicates ONLY updated model parameter weights to the central server
    4. Never transmits private raw patient vitals (HIPAA and GDPR privacy-preserving)
    5. Receives global aggregated model weights and evaluates locally

Usage:
    python client.py --client-id 1 --server 127.0.0.1:8081
    python client.py --client-id 2 --server 127.0.0.1:8081 --epochs 5
    python client.py --client-id 3 --server 127.0.0.1:8081
"""

import argparse
import os
from typing import Dict, List, Tuple

import flwr as fl
import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim
import yaml

from models.diabetes_net import DiabetesNet
from models.losses import FocalLoss
from utils.data_loader import load_client_data
from utils.metrics import evaluate_model, print_clinical_report
from utils.runtime import load_config, resolve_tls_enabled


class DiabetesFlowerClient(fl.client.NumPyClient):
    """
    Flower Client representing a participating hospital/clinic edge node.
    """

    def __init__(
        self,
        client_id: int,
        model: DiabetesNet,
        train_loader,
        val_loader,
        class_weights: torch.Tensor,
        local_epochs: int = 5,
        learning_rate: float = 0.001,
        weight_decay: float = 0.0001,
        focal_gamma: float = 2.0,
        device: torch.device = torch.device("cpu"),
    ):
        self.client_id = client_id
        self.model = model.to(device)
        self.train_loader = train_loader
        self.val_loader = val_loader
        self.device = device
        self.local_epochs = local_epochs

        # Focal Loss with local class weights
        self.criterion = FocalLoss(gamma=focal_gamma, alpha=class_weights.to(device))

        # Adam optimizer with L2 weight decay
        self.optimizer = optim.Adam(
            self.model.parameters(),
            lr=learning_rate,
            weight_decay=weight_decay,
        )

    def get_parameters(self, config: Dict[str, fl.common.Scalar]) -> List[np.ndarray]:
        """Extract local model weights as numpy arrays to send to the server."""
        return [val.cpu().numpy() for _, val in self.model.state_dict().items()]

    def set_parameters(self, parameters: List[np.ndarray]) -> None:
        """Load aggregated global weights into local model."""
        params_dict = zip(self.model.state_dict().keys(), parameters)
        state_dict = {k: torch.tensor(v, dtype=torch.float32) for k, v in params_dict}
        self.model.load_state_dict(state_dict, strict=True)

    def fit(
        self, parameters: List[np.ndarray], config: Dict[str, fl.common.Scalar]
    ) -> Tuple[List[np.ndarray], int, Dict[str, fl.common.Scalar]]:
        """
        Execute local federated training round:
            1. Adopt global weights from server
            2. Train on private patient records for `local_epochs`
            3. Return updated parameter weights + training metrics
        """
        self.set_parameters(parameters)

        epochs = int(config.get("local_epochs", self.local_epochs))
        lr = float(config.get("learning_rate", self.optimizer.param_groups[0]["lr"]))

        # Apply updated learning rate from server
        for param_group in self.optimizer.param_groups:
            param_group["lr"] = lr

        self.model.train()
        total_loss = 0.0
        correct = 0
        total = 0

        for epoch in range(epochs):
            for features, labels in self.train_loader:
                features, labels = features.to(self.device), labels.to(self.device)

                self.optimizer.zero_grad()
                outputs = self.model(features)
                loss = self.criterion(outputs, labels)
                loss.backward()
                self.optimizer.step()

                total_loss += loss.item() * len(labels)
                preds = outputs.argmax(dim=1)
                correct += (preds == labels).sum().item()
                total += len(labels)

        avg_loss = total_loss / total if total > 0 else 0.0
        accuracy = correct / total if total > 0 else 0.0

        print(f"[Hospital Node {self.client_id}] Round Fit Complete — "
              f"Epochs: {epochs} | Loss: {avg_loss:.4f} | Acc: {accuracy:.4f}")

        return self.get_parameters(config={}), len(self.train_loader.dataset), {
            "train_loss": float(avg_loss),
            "train_accuracy": float(accuracy),
            "client_id": float(self.client_id),
        }

    def evaluate(
        self, parameters: List[np.ndarray], config: Dict[str, fl.common.Scalar]
    ) -> Tuple[float, int, Dict[str, fl.common.Scalar]]:
        """
        Evaluate global model on local hospital validation cohort.
        """
        self.set_parameters(parameters)
        loss, metrics = evaluate_model(
            self.model, self.val_loader, self.criterion, self.device
        )

        print(f"[Hospital Node {self.client_id}] Local Validation — "
              f"Loss: {loss:.4f} | Acc: {metrics['accuracy']:.4f} | "
              f"Macro-F1: {metrics['macro_f1']:.4f} | Sensitivity: {metrics['sensitivity']:.4f}")

        return float(loss), len(self.val_loader.dataset), {
            "accuracy": float(metrics["accuracy"]),
            "macro_f1": float(metrics["macro_f1"]),
            "sensitivity": float(metrics["sensitivity"]),
            "specificity": float(metrics["specificity"]),
            "client_id": float(self.client_id),
        }


def main():
    parser = argparse.ArgumentParser(description="FedDiabetes FL Client")
    parser.add_argument("--client-id", type=int, default=int(os.environ.get("CLIENT_ID", 1)),
                        help="Hospital node client ID (1-indexed)")
    parser.add_argument("--server", type=str, default=os.environ.get("SERVER_ADDRESS"),
                        help="Central FL server address (host:port)")
    parser.add_argument("--no-tls", action="store_true",
                        help="Disable TLS even if enabled in config")
    parser.add_argument("--data-dir", type=str, default="./data",
                        help="Base data directory containing client partitions")
    parser.add_argument("--epochs", type=int, default=None,
                        help="Local training epochs per FL round (overrides config)")
    parser.add_argument("--config", type=str, default="config.yaml",
                        help="Path to config file")
    args = parser.parse_args()

    cfg = load_config(args.config)
    fed_cfg = cfg.get("federated", {})
    train_cfg = cfg.get("training", {})
    model_cfg = cfg.get("model", {})
    data_cfg = cfg.get("data", {})
    tls_cfg = cfg.get("tls", {})

    local_epochs = args.epochs or train_cfg.get("local_epochs", 5)
    batch_size = train_cfg.get("batch_size", 32)
    learning_rate = train_cfg.get("learning_rate", 0.001)
    weight_decay = train_cfg.get("weight_decay", 0.0001)
    focal_gamma = train_cfg.get("focal_loss_gamma", 2.0)
    data_dir = args.data_dir or data_cfg.get("data_dir", "./data")
    val_split = data_cfg.get("val_split", 0.2)
    server_address = args.server or fed_cfg.get("server_address", "127.0.0.1:8081")

    print("=" * 65)
    print(f" FedDiabetes Client — Hospital Node #{args.client_id}")
    print(f" Connecting to: {server_address}")
    print(f" Local Epochs: {local_epochs} | Batch Size: {batch_size} | LR: {learning_rate}")
    print("=" * 65)

    # Load local patient records
    train_loader, val_loader, class_weights = load_client_data(
        client_id=args.client_id,
        data_dir=data_dir,
        batch_size=batch_size,
        val_split=val_split,
    )

    # Initialize model
    model = DiabetesNet(
        input_dim=model_cfg.get("input_dim", 8),
        hidden_dim=model_cfg.get("hidden_dims", [64, 64, 32])[0],
        num_classes=model_cfg.get("num_classes", 2),
        dropout=model_cfg.get("dropout", 0.2),
    )
    print(f"[Hospital Node {args.client_id}] Tabular ResNet initialized ({model.count_parameters():,} params)")

    # Client instantiation
    client = DiabetesFlowerClient(
        client_id=args.client_id,
        model=model,
        train_loader=train_loader,
        val_loader=val_loader,
        class_weights=class_weights,
        local_epochs=local_epochs,
        learning_rate=learning_rate,
        weight_decay=weight_decay,
        focal_gamma=focal_gamma,
    )

    # TLS handling
    root_certificates = None
    if resolve_tls_enabled(cfg, no_tls=args.no_tls):
        ca_path = tls_cfg.get("ca_cert", "./certificates/ca.pem")
        if not ca_path or not os.path.exists(ca_path):
            raise FileNotFoundError(
                f"TLS is enabled, but CA certificate was not found at '{ca_path}'. "
                "Copy 'ca.pem' from the AWS server into 'certificates/ca.pem', "
                "or pass --no-tls / set TLS_ENABLED=false."
            )
        with open(ca_path, "rb") as f:
            root_certificates = f.read()
        print(f"[Hospital Node {args.client_id}] TLS enabled with CA: {ca_path}")
    else:
        print(f"[Hospital Node {args.client_id}] TLS disabled (insecure gRPC).")

    # Connect to Flower server
    fl.client.start_numpy_client(
        server_address=server_address,
        client=client,
        root_certificates=root_certificates,
    )

    print(f"\n[Hospital Node {args.client_id}] Federated learning rounds successfully concluded.")


if __name__ == "__main__":
    main()
