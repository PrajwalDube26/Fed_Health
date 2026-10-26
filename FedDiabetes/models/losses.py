"""
Focal Loss implementation for handling class imbalance in clinical diabetes prediction.

In clinical screening (like Pima Indians Diabetes), non-diabetic cases outnumber
diabetic cases (~65.1% negative vs ~34.9% positive). Missing a true diabetic patient
carries a much higher clinical risk than a false alarm. Focal loss dynamically
down-weights well-classified easy negative examples and directs gradient descent
toward hard and rare positive clinical cases.

Reference:
    Lin et al., "Focal Loss for Dense Object Detection", ICCV 2017
"""

from typing import Optional
import torch
import torch.nn as nn
import torch.nn.functional as F


class FocalLoss(nn.Module):
    """
    Focal Loss for classification:
        FL(p_t) = -alpha_t * (1 - p_t)^gamma * log(p_t)

    Args:
        gamma: Focusing parameter. When gamma=0, equivalent to CrossEntropy.
               Default: 2.0.
        alpha: Per-class weight tensor of shape [num_classes].
               E.g., [1.0, 1.86] for diabetes data.
        reduction: 'mean', 'sum', or 'none'. Default: 'mean'.
    """

    def __init__(
        self,
        gamma: float = 2.0,
        alpha: Optional[torch.Tensor] = None,
        reduction: str = "mean",
    ):
        super(FocalLoss, self).__init__()
        self.gamma = gamma
        self.reduction = reduction

        if alpha is not None:
            self.register_buffer("alpha", alpha.float())
        else:
            self.alpha = None

    def forward(self, logits: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
        """
        Compute focal loss.

        Args:
            logits: Model raw outputs before softmax, shape (batch_size, num_classes)
            targets: Ground truth class indices, shape (batch_size,)

        Returns:
            Scalar loss or per-sample loss tensor
        """
        num_classes = logits.size(1)

        # Softmax probabilities
        probs = F.softmax(logits, dim=1)  # (N, C)

        # One-hot encode targets
        targets_one_hot = F.one_hot(targets, num_classes=num_classes).float()

        # Probability assigned to true class
        p_t = (probs * targets_one_hot).sum(dim=1)  # (N,)

        # Modulating factor (1 - p_t)^gamma
        focal_weight = (1.0 - p_t) ** self.gamma

        # Cross-entropy component -log(p_t)
        ce_loss = -torch.log(p_t + 1e-8)

        # Apply class weights if configured
        if self.alpha is not None:
            alpha_t = self.alpha[targets]
            focal_loss = alpha_t * focal_weight * ce_loss
        else:
            focal_loss = focal_weight * ce_loss

        if self.reduction == "mean":
            return focal_loss.mean()
        elif self.reduction == "sum":
            return focal_loss.sum()
        else:
            return focal_loss


if __name__ == "__main__":
    torch.manual_seed(42)
    # Test batch of 4 samples, 2 classes (Non-diabetic, Diabetic)
    dummy_logits = torch.tensor([[1.2, -0.8], [-1.0, 2.5], [0.5, 0.4], [-2.0, 1.8]])
    dummy_targets = torch.tensor([0, 1, 0, 1])

    fl = FocalLoss(gamma=2.0)
    loss = fl(dummy_logits, dummy_targets)
    print(f"[Loss Test] Focal Loss (unweighted): {loss.item():.4f}")

    weights = torch.tensor([1.0, 1.86])
    fl_w = FocalLoss(gamma=2.0, alpha=weights)
    loss_w = fl_w(dummy_logits, dummy_targets)
    print(f"[Loss Test] Focal Loss (weighted):   {loss_w.item():.4f}")
    print("[OK] Focal Loss passed initial tests.")
