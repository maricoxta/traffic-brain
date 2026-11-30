"""Fonte real: Meta Marketing API (Graph API).

Como funciona, em termos de API:
- Cada pedido é um GET em https://graph.facebook.com/{versão}/{objeto}/{aresta}
  ex.: /act_123/campaigns  ("me dê as campanhas da conta 123")
- O token vai no cabeçalho `Authorization: Bearer <token>` (é o "crachá" do código).
  Nunca na URL: URLs aparecem em logs e históricos.
- `fields` diz quais colunas queremos. A Meta só devolve o que for pedido.
- As respostas vêm paginadas: {"data": [...], "paging": {"next": "<url>"}}.
  Seguimos `paging.next` até ele não existir mais.
- Se pedirmos rápido demais, a Meta responde com um erro de limite (rate limit).
  Nesse caso esperamos e tentamos de novo (backoff exponencial).

STATUS: ainda não testado contra uma conta real. Validaremos na conta sandbox.
Permissões necessárias no token: ads_read (métricas) e leads_retrieval (leads).
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from datetime import time as dtime

import requests

log = logging.getLogger(__name__)

GRAPH_URL = "https://graph.facebook.com"

# Códigos de erro da Graph API que significam "espere e tente de novo".
# 1/2: erro temporário | 4: limite do app | 17: limite do usuário | 32: limite da página
# 613: limite de chamadas | 80000-80014: limites de uso por negócio (Business Use Case)
RETRYABLE_ERROR_CODES = {1, 2, 4, 17, 32, 341, 613} | set(range(80000, 80015))

CAMPAIGN_FIELDS = [
    "id", "account_id", "name", "objective", "buying_type", "status", "effective_status",
    "daily_budget", "lifetime_budget", "created_time", "updated_time",
]
ADSET_FIELDS = [
    "id", "account_id", "campaign_id", "name", "status", "effective_status", "optimization_goal",
    "billing_event", "destination_type", "daily_budget", "lifetime_budget", "created_time", "updated_time",
]
AD_FIELDS = [
    "id", "account_id", "campaign_id", "adset_id", "name", "status", "effective_status",
    "creative{id}", "created_time", "updated_time",
]
INSIGHT_FIELDS = [
    "account_id", "account_currency", "campaign_id", "campaign_name", "adset_id", "adset_name",
    "ad_id", "ad_name", "date_start", "date_stop", "spend", "impressions", "reach", "frequency",
    "clicks", "inline_link_clicks", "actions",
]
LEAD_FIELDS = [
    "id", "created_time", "ad_id", "adset_id", "campaign_id", "form_id", "platform",
    "is_organic", "field_data",
]


class MetaApiError(RuntimeError):
    pass


class MetaApiSource:
    def __init__(
        self,
        access_token: str,
        ad_account_id: str,
        api_version: str,
        max_retries: int = 6,
        insights_chunk_days: int = 7,
    ):
        if not access_token or not ad_account_id:
            raise ValueError("META_ACCESS_TOKEN e META_AD_ACCOUNT_ID são obrigatórios para DATA_SOURCE=meta_api")
        self.account = ad_account_id if ad_account_id.startswith("act_") else f"act_{ad_account_id}"
        self.base = f"{GRAPH_URL}/{api_version}"
        self.token = access_token
        self.max_retries = max_retries
        self.insights_chunk_days = insights_chunk_days
        self.session = requests.Session()
        self.session.headers["Authorization"] = f"Bearer {access_token}"

    # ------------------------------------------------------------------ HTTP
    def _request(self, url: str, params: dict | None = None) -> dict:
        for attempt in range(self.max_retries + 1):
            resp = self.session.get(url, params=params, timeout=60)
            try:
                body = resp.json()
            except ValueError:
                body = {}
            error = body.get("error") if isinstance(body, dict) else None
            if resp.ok and not error:
                return body
            code = (error or {}).get("code")
            retryable = resp.status_code >= 500 or code in RETRYABLE_ERROR_CODES
            if not retryable or attempt == self.max_retries:
                # Nunca logar a URL completa: ela pode conter o token.
                msg = (error or {}).get("message", resp.text[:300])
                raise MetaApiError(f"HTTP {resp.status_code} code={code}: {msg}")
            wait = min(2**attempt * 5, 300)
            log.warning("Limite/erro temporário da Meta (code=%s). Tentando de novo em %ss", code, wait)
            time.sleep(wait)
        raise AssertionError("inalcançável")

    def _paginate(self, path: str, params: dict) -> Iterator[dict]:
        url: str | None = f"{self.base}/{path}"
        query: dict | None = {"limit": 500, **params}
        while url:
            body = self._request(url, query)
            yield from body.get("data", [])
            # A URL de `next` já traz todos os parâmetros (inclusive o cursor).
            url = body.get("paging", {}).get("next")
            query = None

    # ------------------------------------------------------------------ entidades
    def campaigns(self) -> Iterator[dict]:
        yield from self._paginate(f"{self.account}/campaigns", {"fields": ",".join(CAMPAIGN_FIELDS)})

    def adsets(self) -> Iterator[dict]:
        yield from self._paginate(f"{self.account}/adsets", {"fields": ",".join(ADSET_FIELDS)})

    def ads(self) -> Iterator[dict]:
        yield from self._paginate(f"{self.account}/ads", {"fields": ",".join(AD_FIELDS)})

    # ------------------------------------------------------------------ desempenho
    def insights(self, since: date, until: date) -> Iterator[dict]:
        # Janelas menores evitam timeouts da API síncrona de Insights.
        start = since
        while start <= until:
            end = min(start + timedelta(days=self.insights_chunk_days - 1), until)
            yield from self._paginate(
                f"{self.account}/insights",
                {
                    "level": "ad",
                    "time_increment": 1,  # uma linha por dia
                    "time_range": json.dumps({"since": start.isoformat(), "until": end.isoformat()}),
                    "fields": ",".join(INSIGHT_FIELDS),
                },
            )
            start = end + timedelta(days=1)

    # ------------------------------------------------------------------ leads
    def leads(self, since: date) -> Iterator[dict]:
        """Busca leads anúncio a anúncio, só nos conjuntos com formulário (destination_type=ON_AD)."""
        form_adsets = {a["id"] for a in self.adsets() if a.get("destination_type") == "ON_AD"}
        since_ts = int(datetime.combine(since, dtime(0), tzinfo=UTC).timestamp())
        filtering = json.dumps([{"field": "time_created", "operator": "GREATER_THAN", "value": since_ts}])
        for ad in self.ads():
            if ad.get("adset_id") not in form_adsets:
                continue
            yield from self._paginate(
                f"{ad['id']}/leads", {"fields": ",".join(LEAD_FIELDS), "filtering": filtering}
            )
