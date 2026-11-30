"""Popula a conta SANDBOX com uma estrutura de campanhas igual à do cliente.

Objetivo: dar à pipeline respostas reais da API para validar (orçamentos em
centavos, status, destination_type, paginação). Nada aqui roda na conta real.

Travas de segurança:
- Recusa qualquer conta diferente de SANDBOX_AD_ACCOUNT_ID.
- Confere pela API que o nome da conta contém "sandbox".
- Tudo é criado PAUSADO.
- Idempotente: objetos com o mesmo nome não são recriados.

Uso:
    SANDBOX_AD_ACCOUNT_ID=... SANDBOX_PAGE_ID=... uv run python -m scripts.seed_sandbox
"""

from __future__ import annotations

import json
import os
import sys

import requests

API = f"https://graph.facebook.com/{os.getenv('META_API_VERSION', 'v26.0')}"
TOKEN = os.getenv("META_ACCESS_TOKEN", "proxy-injected")  # o proxy do ambiente injeta o real

ACCOUNT_ID = os.environ["SANDBOX_AD_ACCOUNT_ID"].removeprefix("act_")
PAGE_ID = os.environ["SANDBOX_PAGE_ID"]
ACT = f"act_{ACCOUNT_ID}"

TARGETING_BR = {
    "geo_locations": {"countries": ["BR"]},
    "age_min": 25,
    "age_max": 45,
    # Exigido nas versões recentes da API: liga/desliga o público Advantage+.
    "targeting_automation": {"advantage_audience": 0},
}

STRUCTURE = [
    {
        "name": "[LEADS] Formulário | Público Frio",
        "daily_budget": 30000,  # CBO: orçamento na campanha, em centavos
        "adsets": [
            {"name": "Lookalike 1% Clientes", "destination_type": "ON_AD"},
            {"name": "Interesse Amplo 25-45", "destination_type": "ON_AD"},
        ],
    },
    {
        "name": "[LEADS] Formulário | Remarketing",
        "daily_budget": None,  # orçamento nos conjuntos
        "adsets": [
            {"name": "Visitantes Site 30d", "destination_type": "ON_AD", "daily_budget": 6000},
            {"name": "Engajados IG 60d", "destination_type": "ON_AD", "daily_budget": 6000},
        ],
    },
]


class GraphError(RuntimeError):
    pass


def _session() -> requests.Session:
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {TOKEN}"
    return s


SESSION = _session()


def call(method: str, path: str, **data) -> dict:
    payload = {k: json.dumps(v) if isinstance(v, (dict, list)) else v for k, v in data.items()}
    resp = SESSION.request(method, f"{API}/{path}", data=payload if method == "POST" else None,
                           params=payload if method == "GET" else None, timeout=60)
    body = resp.json()
    if "error" in body:
        e = body["error"]
        detail = e.get("error_user_msg") or e.get("message")
        raise GraphError(f"{method} {path}: code={e.get('code')} subcode={e.get('error_subcode')} {detail}")
    return body


def guard() -> None:
    acc = call("GET", ACT, fields="name,currency,timezone_name")
    if "sandbox" not in acc["name"].lower():
        sys.exit(f"ABORTADO: a conta {ACT} ({acc['name']}) não parece ser sandbox.")
    print(f"Conta alvo: {acc['name']} ({ACT}) {acc['currency']} {acc['timezone_name']}")


def existing(edge: str) -> dict[str, str]:
    data = call("GET", f"{ACT}/{edge}", fields="id,name", limit=500).get("data", [])
    return {d["name"]: d["id"] for d in data}


def ensure_campaign(spec: dict, current: dict[str, str]) -> str:
    if spec["name"] in current:
        print(f"  = campanha já existe: {spec['name']}")
        return current[spec["name"]]
    params = {
        "name": spec["name"],
        "objective": "OUTCOME_LEADS",
        "status": "PAUSED",
        "special_ad_categories": [],
    }
    if spec["daily_budget"]:
        params |= {"daily_budget": spec["daily_budget"], "bid_strategy": "LOWEST_COST_WITHOUT_CAP"}
    else:
        params["is_adset_budget_sharing_enabled"] = False
    cid = call("POST", f"{ACT}/campaigns", **params)["id"]
    print(f"  + campanha criada: {spec['name']} ({cid})")
    return cid


def ensure_adset(campaign_id: str, spec: dict, current: dict[str, str]) -> str:
    if spec["name"] in current:
        print(f"    = conjunto já existe: {spec['name']}")
        return current[spec["name"]]
    params = {
        "name": spec["name"],
        "campaign_id": campaign_id,
        "status": "PAUSED",
        "billing_event": "IMPRESSIONS",
        "optimization_goal": "LEAD_GENERATION",
        "destination_type": spec["destination_type"],
        "promoted_object": {"page_id": PAGE_ID},
        "targeting": TARGETING_BR,
    }
    if spec.get("daily_budget"):
        params |= {"daily_budget": spec["daily_budget"], "bid_strategy": "LOWEST_COST_WITHOUT_CAP"}
    aid = call("POST", f"{ACT}/adsets", **params)["id"]
    print(f"    + conjunto criado: {spec['name']} ({aid})")
    return aid


def main() -> None:
    guard()
    campaigns, adsets = existing("campaigns"), existing("adsets")
    for spec in STRUCTURE:
        cid = ensure_campaign(spec, campaigns)
        for adset in spec["adsets"]:
            ensure_adset(cid, adset, adsets)


if __name__ == "__main__":
    try:
        main()
    except GraphError as e:
        sys.exit(f"ERRO DA API: {e}")
