"""
FedDiabetes Model Architectures and Loss Functions
"""

from .diabetes_net import DiabetesNet
from .losses import FocalLoss

__all__ = ["DiabetesNet", "FocalLoss"]
