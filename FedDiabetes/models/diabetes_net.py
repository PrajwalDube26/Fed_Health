"""
Deep Tabular Residual Neural Network for Clinical Diabetes Prediction.

Architecture:
    Input (8 clinical biomarkers)
       ↓
    Dense Stem: Linear(8 → 64) + BatchNorm1d + LeakyReLU
       ↓
    Residual Block: Linear(64 → 64) + BN + LeakyReLU + Dropout(0.2) + Linear(64 → 64) + BN
       + Skip Connection (Identity)
       ↓
    Bottleneck Block: Linear(64 → 32) + BatchNorm1d + LeakyReLU + Dropout(0.1)
       ↓
    Classifier Head: Linear(32 → 2) (Logits for Non-Diabetic vs Diabetic)

This architecture prevents gradient vanishing, stabilizes federated local training
across heterogeneous client distributions via batch normalization, and regularizes
against overfitting on small hospital datasets using targeted dropout.
"""

from typing import List, Tuple
import torch
import torch.nn as nn
import torch.nn.functional as F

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

CLASS_NAMES = ["Non-Diabetic (Healthy)", "Diabetic"]
CLASS_SHORT = ["Non-Diabetic", "Diabetic"]


class TabularResidualBlock(nn.Module):
    """
    Residual block for tabular features with skip connection, batch normalization,
    and dropout.
    """

    def __init__(self, hidden_dim: int = 64, dropout: float = 0.2):
        super(TabularResidualBlock, self).__init__()
        self.fc1 = nn.Linear(hidden_dim, hidden_dim)
        self.bn1 = nn.BatchNorm1d(hidden_dim)
        self.act1 = nn.LeakyReLU(negative_slope=0.1, inplace=True)
        self.drop = nn.Dropout(p=dropout)

        self.fc2 = nn.Linear(hidden_dim, hidden_dim)
        self.bn2 = nn.BatchNorm1d(hidden_dim)
        self.act2 = nn.LeakyReLU(negative_slope=0.1, inplace=True)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        residual = x
        out = self.fc1(x)
        out = self.bn1(out)
        out = self.act1(out)
        out = self.drop(out)

        out = self.fc2(out)
        out = self.bn2(out)

        out = out + residual  # Skip connection
        out = self.act2(out)
        return out


class DiabetesNet(nn.Module):
    """
    Compact Tabular Residual Deep Neural Network for Federated Diabetes Risk Diagnosis.

    Total parameters: ~10K - ideal for federated edge learning and fast transmission.
    """

    def __init__(
        self,
        input_dim: int = 8,
        hidden_dim: int = 64,
        num_classes: int = 2,
        dropout: float = 0.2,
    ):
        super(DiabetesNet, self).__init__()
        self.input_dim = input_dim
        self.hidden_dim = hidden_dim
        self.num_classes = num_classes

        # Input stem projection
        self.stem = nn.Sequential(
            nn.Linear(input_dim, hidden_dim),
            nn.BatchNorm1d(hidden_dim),
            nn.LeakyReLU(negative_slope=0.1, inplace=True),
        )

        # Residual Block
        self.res_block = TabularResidualBlock(hidden_dim=hidden_dim, dropout=dropout)

        # Bottleneck layer
        self.bottleneck = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.BatchNorm1d(hidden_dim // 2),
            nn.LeakyReLU(negative_slope=0.1, inplace=True),
            nn.Dropout(p=dropout / 2.0),
        )

        # Classification head
        self.classifier = nn.Linear(hidden_dim // 2, num_classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """
        Forward pass.

        Args:
            x: Input tensor of shape (batch_size, 8)

        Returns:
            Logits tensor of shape (batch_size, 2)
        """
        out = self.stem(x)
        out = self.res_block(out)
        out = self.bottleneck(out)
        logits = self.classifier(out)
        return logits

    @torch.no_grad()
    def predict_proba(self, x: torch.Tensor) -> torch.Tensor:
        """Return class probabilities via Softmax (batch_size, num_classes)."""
        self.eval()
        logits = self.forward(x)
        return F.softmax(logits, dim=1)

    @torch.no_grad()
    def predict(self, x: torch.Tensor) -> torch.Tensor:
        """Return predicted class index (0 or 1)."""
        probs = self.predict_proba(x)
        return probs.argmax(dim=1)

    def count_parameters(self) -> int:
        """Total trainable parameters in the model."""
        return sum(p.numel() for p in self.parameters() if p.requires_grad)


if __name__ == "__main__":
    model = DiabetesNet(input_dim=8, hidden_dim=64, num_classes=2)
    print(f"[DiabetesNet] Model architecture initialized successfully.")
    print(f"[DiabetesNet] Trainable parameters: {model.count_parameters():,}")

    dummy_input = torch.randn(8, 8)
    logits = model(dummy_input)
    probs = model.predict_proba(dummy_input)
    preds = model.predict(dummy_input)

    print(f"  Input shape:       {dummy_input.shape}")
    print(f"  Logits shape:      {logits.shape}")
    print(f"  Probabilities sum: {probs.sum(dim=1)}")
    print(f"  Predictions:       {preds.tolist()}")
    assert logits.shape == (8, 2), f"Expected (8, 2), got {logits.shape}"
    print("[OK] DiabetesNet forward and probability prediction tests passed.")
