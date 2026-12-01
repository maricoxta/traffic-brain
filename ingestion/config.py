"""Configuração lida de variáveis de ambiente (nunca hardcode de segredo)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import quote

from dotenv import load_dotenv

load_dotenv()


def _env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name, default)
    return value if value not in ("", None) else default


@dataclass(frozen=True)
class Settings:
    # Qual fonte alimenta a pipeline: "synthetic" (agora) ou "meta_api" (sandbox/produção)
    data_source: str = field(default_factory=lambda: _env("DATA_SOURCE", "synthetic"))

    # Janela de reprocessamento: a Meta revisa conversões retroativamente
    # (janelas de atribuição de até 28 dias), então recarregamos os últimos N dias.
    lookback_days: int = field(default_factory=lambda: int(_env("LOOKBACK_DAYS", "28")))
    # Na primeira execução (sem estado), quanto histórico buscar.
    backfill_days: int = field(default_factory=lambda: int(_env("BACKFILL_DAYS", "90")))
    # "Hoje" da pipeline. Permite simular execuções em datas passadas.
    as_of: date = field(
        default_factory=lambda: date.fromisoformat(_env("AS_OF_DATE") or date.today().isoformat())
    )

    # Campos do formulário de lead que podem ser gravados em texto puro (não-PII).
    # Email e telefone são gravados apenas como hash; todo o resto é descartado.
    lead_fields_allowlist: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            f.strip() for f in (_env("LEAD_FIELDS_ALLOWLIST", "interesse") or "").split(",") if f.strip()
        )
    )

    # Meta Marketing API
    meta_access_token: str | None = field(default_factory=lambda: _env("META_ACCESS_TOKEN"))
    meta_ad_account_id: str | None = field(default_factory=lambda: _env("META_AD_ACCOUNT_ID"))
    meta_api_version: str = field(default_factory=lambda: _env("META_API_VERSION", "v26.0"))

    # Schema de destino dos dados brutos. Separe fontes diferentes (ex.: raw_meta_sandbox)
    # para nunca misturar dados sintéticos, de sandbox e de produção.
    raw_dataset: str = field(default_factory=lambda: _env("RAW_DATASET", "raw_meta"))

    synthetic_seed: int = field(default_factory=lambda: int(_env("SYNTHETIC_SEED", "42")))

    # Postgres (local em dev, Supabase em produção)
    pg_host: str = field(default_factory=lambda: _env("PG_HOST", "localhost"))
    pg_port: str = field(default_factory=lambda: _env("PG_PORT", "5432"))
    pg_user: str = field(default_factory=lambda: _env("PG_USER", "traffic"))
    pg_password: str = field(default_factory=lambda: _env("PG_PASSWORD", ""))
    pg_database: str = field(default_factory=lambda: _env("PG_DATABASE", "traffic_brain"))
    pg_sslmode: str = field(default_factory=lambda: _env("PG_SSLMODE", "prefer"))

    @property
    def pg_connection_string(self) -> str:
        return (
            f"postgresql://{quote(self.pg_user)}:{quote(self.pg_password)}"
            f"@{self.pg_host}:{self.pg_port}/{self.pg_database}?sslmode={self.pg_sslmode}"
        )
