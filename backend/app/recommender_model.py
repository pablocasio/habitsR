"""
recommender_model.py — Arquitectura del recomendador RF-DL-03.

Se separa del script de entrenamiento para que la inferencia (`recommender.py`)
pueda reconstruir exactamente la misma red al cargar `recommender_model.pt`.
"""

import torch
from torch import nn


class TwoTowerRanker(nn.Module):
    """Torre de usuario + torre de hábito + MLP de ranking."""

    def __init__(self, user_dim: int, item_dim: int, dropout: float = 0.2):
        super().__init__()
        self.user_tower = nn.Sequential(
            nn.Linear(user_dim, 64),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(64, 32),
            nn.ReLU(),
        )
        self.item_tower = nn.Sequential(
            nn.Linear(item_dim, 64),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(64, 32),
            nn.ReLU(),
        )
        # 32 (usuario) + 32 (ítem) + 32 (interacción elemento a elemento)
        self.ranker = nn.Sequential(
            nn.Linear(96, 128),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(128, 64),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(64, 32),
            nn.ReLU(),
            nn.Linear(32, 1),
        )

    def forward(self, usuario: torch.Tensor, item: torch.Tensor) -> torch.Tensor:
        u = self.user_tower(usuario)
        i = self.item_tower(item)
        interaccion = u * i
        return self.ranker(torch.cat([u, i, interaccion], dim=1)).squeeze(-1)
