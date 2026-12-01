"""Pipeline de ingestão: fonte de anúncios -> Postgres (schema raw_meta) via dlt.

Uso:
    uv run python -m ingestion.pipeline                 # usa AS_OF_DATE ou hoje
    uv run python -m ingestion.pipeline --as-of 2026-11-20
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import re
from dataclasses import replace
from datetime import date, timedelta

import dlt

from ingestion.config import Settings
from ingestion.sources.base import AdsSource

log = logging.getLogger("ingestion")

PIPELINE_NAME = "meta_ads"

# Colunas declaradas explicitamente. A Meta OMITE campos vazios (ex.: lifetime_budget
# quando não existe). Sem esta declaração, a coluna nem seria criada e o dbt quebraria.
def _text() -> dict:
    # Um dict novo por coluna: o dlt modifica o hint em memória.
    return {"data_type": "text", "nullable": True}


ENTITY_COLUMNS = {c: _text() for c in ("daily_budget", "lifetime_budget", "effective_status", "updated_time")}
INSIGHT_COLUMNS = {
    c: _text()
    for c in ("spend", "impressions", "reach", "frequency", "clicks", "inline_link_clicks", "date_start")
}
LEAD_COLUMNS = {c: _text() for c in ("email_sha256", "phone_sha256", "created_time")}
VENDA_COLUMNS = {
    c: _text() for c in ("email_sha256", "phone_sha256", "created_at", "amount", "utm_source", "utm_content")
}


# ---------------------------------------------------------------------- janela
def insights_window(
    as_of: date, last_until: date | None, lookback_days: int, backfill_days: int
) -> tuple[date, date]:
    """Calcula o intervalo de datas a (re)carregar.

    - Só dias completos: termina ontem.
    - Primeira execução: busca `backfill_days` de histórico.
    - Execuções seguintes: recarrega os últimos `lookback_days` (dados que a Meta
      ainda pode revisar). Se a pipeline ficou parada mais que isso, recomeça
      de onde parou para não deixar buraco.
    """
    until = as_of - timedelta(days=1)
    if last_until is None:
        return until - timedelta(days=backfill_days - 1), until
    since = min(until - timedelta(days=lookback_days - 1), last_until + timedelta(days=1))
    return since, until


# ---------------------------------------------------------------------- PII
def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def normalize_email(email: str) -> str:
    return email.strip().lower()


def normalize_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone)
    if len(digits) in (10, 11):  # número brasileiro sem DDI
        digits = "55" + digits
    return digits


def anonymize_lead(lead: dict, allowlist: tuple[str, ...]) -> dict:
    """Privacidade desde a origem (LGPD): nome/email/telefone nunca chegam ao banco em texto puro.

    Email e telefone viram hash SHA-256 de valores normalizados. O CRM aplicará a
    mesma normalização + hash, permitindo cruzar lead x venda sem expor o dado.
    Campos fora da allowlist são descartados.
    """
    out = {k: v for k, v in lead.items() if k != "field_data"}
    for f in lead.get("field_data", []):
        name, values = f.get("name"), f.get("values") or []
        if not values:
            continue
        if name == "email":
            out["email_sha256"] = _sha256(normalize_email(values[0]))
        elif name == "phone_number":
            out["phone_sha256"] = _sha256(normalize_phone(values[0]))
        elif name in allowlist:
            out[f"field_{name}"] = values[0]
    return out


def anonymize_venda(venda: dict) -> dict:
    """Mesma regra dos leads: nome descartado, e-mail e telefone só como hash normalizado.

    Usar a MESMA normalização dos leads é o que permite cruzar venda e lead pelo hash.
    """
    out = {k: v for k, v in venda.items() if k != "client"}
    client = venda.get("client") or {}
    if client.get("email"):
        out["email_sha256"] = _sha256(normalize_email(client["email"]))
    if client.get("cellphone"):
        out["phone_sha256"] = _sha256(normalize_phone(client["cellphone"]))
    return out


# ---------------------------------------------------------------------- fonte
def build_source(settings: Settings) -> AdsSource:
    if settings.data_source == "synthetic":
        from ingestion.sources.synthetic import SyntheticSource

        return SyntheticSource(seed=settings.synthetic_seed, as_of=settings.as_of)
    if settings.data_source == "meta_api":
        from ingestion.sources.meta_api import MetaApiSource

        return MetaApiSource(
            access_token=settings.meta_access_token,
            ad_account_id=settings.meta_ad_account_id,
            api_version=settings.meta_api_version,
        )
    raise ValueError(f"DATA_SOURCE desconhecido: {settings.data_source}")


@dlt.source(name="meta_ads")
def meta_ads(src: AdsSource, settings: Settings):
    # Entidades: estado atual (merge por id). O histórico de mudanças de status e
    # orçamento é capturado pelos snapshots do dbt.
    @dlt.resource(write_disposition="merge", primary_key="id", columns=ENTITY_COLUMNS)
    def campaigns():
        yield from src.campaigns()

    @dlt.resource(write_disposition="merge", primary_key="id", columns=ENTITY_COLUMNS)
    def adsets():
        yield from src.adsets()

    @dlt.resource(write_disposition="merge", primary_key="id", columns=ENTITY_COLUMNS)
    def ads():
        yield from src.ads()

    # Desempenho: merge por (anúncio, dia). Reprocessar a janela sobrescreve os
    # valores revisados pela Meta sem duplicar linhas (idempotente).
    @dlt.resource(write_disposition="merge", primary_key=("ad_id", "date_start"), columns=INSIGHT_COLUMNS)
    def insights():
        state = dlt.current.resource_state()
        last = state.get("last_until")
        since, until = insights_window(
            settings.as_of, date.fromisoformat(last) if last else None,
            settings.lookback_days, settings.backfill_days,
        )
        log.info("insights: carregando %s a %s", since, until)
        yield from src.insights(since, until)
        # O estado só é persistido se a carga inteira der certo (o dlt grava junto com os dados).
        state["last_until"] = until.isoformat()

    # Leads não mudam depois de criados, mas relemos alguns dias para não perder
    # leads que chegaram atrasados na API.
    @dlt.resource(write_disposition="merge", primary_key="id", columns=LEAD_COLUMNS)
    def leads():
        state = dlt.current.resource_state()
        last = state.get("last_until")
        since, until = insights_window(
            settings.as_of, date.fromisoformat(last) if last else None, 3, settings.backfill_days,
        )
        for lead in src.leads(since):
            yield anonymize_lead(lead, settings.lead_fields_allowlist)
        state["last_until"] = until.isoformat()

    resources = [campaigns, adsets, ads, insights, leads]

    # Vendas da plataforma de pagamento (Greenn). Por enquanto só a fonte sintética as gera;
    # o cliente da API/webhook da Greenn entra quando tivermos acesso.
    if hasattr(src, "vendas"):
        @dlt.resource(write_disposition="merge", primary_key="id", columns=VENDA_COLUMNS)
        def vendas_greenn():
            state = dlt.current.resource_state()
            last = state.get("last_until")
            since, until = insights_window(
                settings.as_of, date.fromisoformat(last) if last else None, 15, settings.backfill_days,
            )
            for venda in src.vendas(since):
                yield anonymize_venda(venda)
            state["last_until"] = until.isoformat()

        resources.append(vendas_greenn)

    return resources


def run(settings: Settings) -> None:
    pipeline = dlt.pipeline(
        # Um pipeline (e um estado incremental) por dataset de destino.
        pipeline_name=f"{PIPELINE_NAME}__{settings.raw_dataset}",
        destination=dlt.destinations.postgres(credentials=settings.pg_connection_string),
        dataset_name=settings.raw_dataset,
    )
    src = build_source(settings)
    info = pipeline.run(meta_ads(src, settings))
    log.info(info)
    print(pipeline.last_trace.last_normalize_info)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--as-of", type=date.fromisoformat, help="Data 'hoje' da execução (AAAA-MM-DD)")
    args = parser.parse_args()
    settings = Settings()
    if args.as_of:
        settings = replace(settings, as_of=args.as_of)
    run(settings)


if __name__ == "__main__":
    main()
