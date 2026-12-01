"""Contrato que toda fonte de dados de anúncios precisa cumprir.

A pipeline só conhece este contrato. Trocar a fonte sintética pela API real
é uma mudança de configuração (DATA_SOURCE), não de código.

Todas as fontes devolvem dicionários NO FORMATO DA META GRAPH API:
- números vêm como string ("123.45", "4567")
- orçamentos vêm em centavos ("15000" = R$ 150,00)
- conversões vêm na lista `actions` [{"action_type": ..., "value": ...}]
- campos sem valor são OMITIDOS (não vêm como null)
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from typing import Protocol


class AdsSource(Protocol):
    def campaigns(self) -> Iterator[dict]: ...

    def adsets(self) -> Iterator[dict]: ...

    def ads(self) -> Iterator[dict]: ...

    def insights(self, since: date, until: date) -> Iterator[dict]:
        """Desempenho diário no nível do anúncio (level=ad, time_increment=1)."""
        ...

    def leads(self, since: date) -> Iterator[dict]:
        """Leads individuais dos formulários instantâneos (Lead Ads)."""
        ...
