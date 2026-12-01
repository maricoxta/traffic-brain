"""Fonte sintética que imita a Meta Marketing API para uma conta de geração de leads.

Por que existe: ainda não temos acesso à conta real do cliente. Este gerador
devolve dados no MESMO formato da Graph API, então a pipeline e o dbt são
construídos e testados agora e passam a ler a conta real só trocando
DATA_SOURCE=meta_api.

Comportamentos reais simulados (são eles que tornam a engenharia interessante):
- Rotação de criativos: a cada ~30 dias entram anúncios novos e os antigos são pausados.
- Fadiga de criativo: o CTR cai conforme o anúncio envelhece.
- Distribuição de orçamento: a Meta entrega mais verba para anúncios que performam melhor.
- Orçamento em dois níveis: uma campanha com orçamento na campanha (CBO) e
  outras com orçamento no conjunto de anúncios.
- Reprocessamento retroativo: leads de landing page (pixel) continuam sendo
  atribuídos a dias passados, então o número de um dia muda entre execuções.
  Leads de formulário instantâneo são contabilizados na hora.
- Fuso horário: métricas diárias usam o fuso da conta (America/Sao_Paulo),
  mas o `created_time` dos leads vem em UTC.
- Qualidade oculta do lead: alguns anúncios geram leads baratos que não viram
  venda. A Meta não enxerga isso; só o CRM enxergará (Fase 2).

Determinismo: o resultado de um (anúncio, dia) depende apenas da seed, nunca de
quando a pipeline rodou. Só a "maturidade" das conversões de pixel depende de as_of.
"""

from __future__ import annotations

import hashlib
import math
import random
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

ACCOUNT_ID = "100000001"
ACCOUNT_TZ = ZoneInfo("America/Sao_Paulo")
ACCOUNT_START = date(2026, 6, 1)
WAVE_DAYS = 30
ADS_PER_WAVE = 3
CTR_FATIGUE_FLOOR = 0.45  # CTR nunca cai abaixo de 45% do inicial

# Fração dos leads de pixel já atribuídos N dias depois do dia do clique.
PIXEL_MATURITY_BY_LAG = {0: 0.65, 1: 0.80, 2: 0.90, 3: 0.95, 4: 0.97, 5: 0.98, 6: 0.99}

CREATIVE_THEMES = [
    "Depoimento Cliente",
    "Antes e Depois",
    "Oferta Avaliação Gratuita",
    "Vídeo Especialista",
    "Carrossel Benefícios",
    "Bastidores da Clínica",
]

# (nome da campanha, destino, orçamento CBO em centavos ou None, público, conjuntos, orçamento por conjunto)
CAMPAIGN_BLUEPRINT = [
    ("[LEADS] Formulário | Público Frio", "ON_AD", 30000, "frio",
     ["Lookalike 1% Clientes", "Interesse Amplo 25-45"], None),
    ("[LEADS] Formulário | Remarketing", "ON_AD", None, "remarketing",
     ["Visitantes Site 30d", "Engajados IG 60d"], 6000),
    ("[LEADS] Landing Page | Interesses", "WEBSITE", None, "interesses",
     ["Interesses Saúde", "Interesses Bem-estar"], 15000),
]

# Faixas dos parâmetros ocultos por público: (ctr, cvr, cpm_brl, qualidade_do_lead)
AUDIENCE_PARAMS = {
    "frio": ((0.007, 0.014), (0.08, 0.15), (22, 35), (0.06, 0.18)),
    "remarketing": ((0.012, 0.022), (0.12, 0.22), (45, 70), (0.15, 0.30)),
    "interesses": ((0.008, 0.014), (0.08, 0.15), (25, 40), (0.08, 0.20)),
}

FIRST_NAMES = ["Ana", "Bruno", "Carla", "Diego", "Elisa", "Fábio", "Gabriela", "Hugo", "Isabela", "João"]
LAST_NAMES = ["Silva", "Souza", "Oliveira", "Santos", "Lima", "Pereira", "Costa", "Almeida"]
INTERESTS = ["Avaliação", "Tratamento", "Só informação"]

# Produtos vendidos no perpétuo (formato inspirado no webhook de venda da Greenn).
# (id, nome, preço em R$, fração das vendas)
PRODUTOS = [("money-expert", "Money Expert", 2200.00, 0.85), ("alcateia", "Alcateia", 6000.00, 0.15)]
JANELA_COMPRA_DIAS = 14  # um lead compra até 14 dias depois do cadastro


def _rng(*parts: object) -> random.Random:
    digest = hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()
    return random.Random(int(digest[:16], 16))


def _meta_id(prefix: str, *parts: object) -> str:
    """IDs da Meta são inteiros grandes serializados como string."""
    digest = int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:15], 16)
    return f"{prefix}{digest % 10**13:013d}"


def _meta_local_ts(d: date, hour: int = 10) -> str:
    """Timestamps de entidades vêm no fuso da conta, ex.: 2026-06-01T10:00:00-0300."""
    return datetime.combine(d, time(hour), tzinfo=ACCOUNT_TZ).strftime("%Y-%m-%dT%H:%M:%S%z")


@dataclass(frozen=True)
class CampaignSpec:
    id: str
    name: str
    destination: str
    daily_budget_cents: int | None
    audience: str
    created: date


@dataclass(frozen=True)
class AdsetSpec:
    id: str
    campaign_id: str
    name: str
    destination: str
    audience: str
    daily_budget_cents: int | None
    form_id: str | None
    created: date


@dataclass(frozen=True)
class AdSpec:
    id: str
    adset_id: str
    campaign_id: str
    name: str
    creative_id: str
    launch: date
    end: date  # exclusivo: o anúncio entrega até end - 1
    base_ctr: float
    cvr: float
    cpm: float
    fatigue: float
    lead_quality: float  # probabilidade (oculta) de o lead virar venda

    def delivering_on(self, d: date) -> bool:
        return self.launch <= d < self.end


class SyntheticSource:
    def __init__(self, seed: int, as_of: date):
        self.seed = seed
        self.as_of = as_of
        self._campaigns: list[CampaignSpec] = []
        self._adsets: list[AdsetSpec] = []
        self._ads: list[AdSpec] = []
        self._build_entities()
        self._ads_by_adset: dict[str, list[AdSpec]] = {}
        for ad in self._ads:
            self._ads_by_adset.setdefault(ad.adset_id, []).append(ad)
        self._adset_by_id = {a.id: a for a in self._adsets}
        self._campaign_by_id = {c.id: c for c in self._campaigns}
        self._day_cache: dict[tuple[str, date], dict[str, dict]] = {}

    # ------------------------------------------------------------------ entidades
    def _build_entities(self) -> None:
        created = ACCOUNT_START - timedelta(days=2)
        for c_name, dest, cbo_budget, audience, adset_names, adset_budget in CAMPAIGN_BLUEPRINT:
            camp = CampaignSpec(
                id=_meta_id("12021", self.seed, c_name), name=c_name, destination=dest,
                daily_budget_cents=cbo_budget, audience=audience, created=created,
            )
            self._campaigns.append(camp)
            form_id = _meta_id("13", self.seed, "form", c_name) if dest == "ON_AD" else None
            for as_name in adset_names:
                adset = AdsetSpec(
                    id=_meta_id("12022", self.seed, c_name, as_name), campaign_id=camp.id,
                    name=as_name, destination=dest, audience=audience,
                    daily_budget_cents=adset_budget, form_id=form_id, created=created,
                )
                self._adsets.append(adset)
                self._build_ads(camp, adset)

    def _build_ads(self, camp: CampaignSpec, adset: AdsetSpec) -> None:
        ctr_r, cvr_r, cpm_r, qual_r = AUDIENCE_PARAMS[adset.audience]
        wave = 0
        while True:
            for slot in range(ADS_PER_WAVE):
                r = _rng(self.seed, "ad", adset.id, wave, slot)
                launch = ACCOUNT_START + timedelta(days=WAVE_DAYS * wave + r.randint(0, 3))
                if launch > self.as_of:
                    return
                theme = CREATIVE_THEMES[(wave * ADS_PER_WAVE + slot) % len(CREATIVE_THEMES)]
                cvr = r.uniform(*cvr_r)
                quality = r.uniform(*qual_r)
                # Caso plantado: criativo "isca" gera lead barato que quase nunca compra.
                if adset.name == "Interesse Amplo 25-45" and slot == 0:
                    theme, cvr, quality = "Promo Relâmpago - Grátis", cvr * 2.2, quality * 0.1
                self._ads.append(AdSpec(
                    id=_meta_id("12023", self.seed, adset.id, wave, slot), adset_id=adset.id,
                    campaign_id=camp.id, name=f"AD{wave + 1:02d}.{slot + 1} | {theme}",
                    creative_id=_meta_id("12024", self.seed, adset.id, wave, slot),
                    launch=launch, end=launch + timedelta(days=r.randint(28, 45)),
                    base_ctr=r.uniform(*ctr_r), cvr=cvr, cpm=r.uniform(*cpm_r),
                    fatigue=r.uniform(0.01, 0.04), lead_quality=quality,
                ))
            wave += 1

    def _status(self, end: date | None) -> str:
        return "ACTIVE" if end is None or self.as_of < end else "PAUSED"

    def campaigns(self) -> Iterator[dict]:
        for c in self._campaigns:
            row = {
                "id": c.id, "account_id": ACCOUNT_ID, "name": c.name, "objective": "OUTCOME_LEADS",
                "buying_type": "AUCTION", "status": "ACTIVE", "effective_status": "ACTIVE",
                "created_time": _meta_local_ts(c.created), "updated_time": _meta_local_ts(c.created),
            }
            if c.daily_budget_cents is not None:
                row["daily_budget"] = str(c.daily_budget_cents)
            yield row

    def adsets(self) -> Iterator[dict]:
        for a in self._adsets:
            row = {
                "id": a.id, "account_id": ACCOUNT_ID, "campaign_id": a.campaign_id, "name": a.name,
                "status": "ACTIVE", "effective_status": "ACTIVE",
                "optimization_goal": "LEAD_GENERATION" if a.destination == "ON_AD" else "OFFSITE_CONVERSIONS",
                "billing_event": "IMPRESSIONS", "destination_type": a.destination,
                "created_time": _meta_local_ts(a.created), "updated_time": _meta_local_ts(a.created),
            }
            if a.daily_budget_cents is not None:
                row["daily_budget"] = str(a.daily_budget_cents)
            yield row

    def ads(self) -> Iterator[dict]:
        for ad in self._ads:
            status = self._status(ad.end)
            yield {
                "id": ad.id, "account_id": ACCOUNT_ID, "campaign_id": ad.campaign_id,
                "adset_id": ad.adset_id, "name": ad.name, "status": status, "effective_status": status,
                "creative": {"id": ad.creative_id},
                "created_time": _meta_local_ts(ad.launch),
                "updated_time": _meta_local_ts(ad.end if status == "PAUSED" else ad.launch),
            }

    # ------------------------------------------------------------------ desempenho
    def _adset_budget_brl(self, adset: AdsetSpec, d: date) -> float:
        if adset.daily_budget_cents is not None:
            return adset.daily_budget_cents / 100
        # CBO: a Meta divide o orçamento da campanha entre os conjuntos.
        camp = self._campaign_by_id[adset.campaign_id]
        siblings = [a for a in self._adsets if a.campaign_id == camp.id]
        weights = {a.id: _rng(self.seed, "cbo", a.id, d).uniform(0.35, 0.65) for a in siblings}
        return camp.daily_budget_cents / 100 * weights[adset.id] / sum(weights.values())

    def _adset_day(self, adset_id: str, d: date) -> dict[str, dict]:
        """Métricas FINAIS (já maduras) de cada anúncio do conjunto no dia (memoizado)."""
        key = (adset_id, d)
        if key not in self._day_cache:
            self._day_cache[key] = self._compute_adset_day(adset_id, d)
        return self._day_cache[key]

    def _compute_adset_day(self, adset_id: str, d: date) -> dict[str, dict]:
        adset = self._adset_by_id[adset_id]
        live = [ad for ad in self._ads_by_adset.get(adset_id, []) if ad.delivering_on(d)]
        if not live:
            return {}
        budget = self._adset_budget_brl(adset, d)
        rngs = {ad.id: _rng(self.seed, "day", ad.id, d) for ad in live}
        weights = {ad.id: ad.base_ctr * ad.cvr * rngs[ad.id].uniform(0.7, 1.3) for ad in live}
        total_w = sum(weights.values())
        out = {}
        for ad in live:
            r = rngs[ad.id]
            age = (d - ad.launch).days
            spend = budget * weights[ad.id] / total_w * r.uniform(0.90, 1.00)
            impressions = int(spend / (ad.cpm * r.uniform(0.9, 1.1)) * 1000)
            freq = r.uniform(1.05, 1.25) + (0.4 if adset.audience == "remarketing" else 0.0)
            reach = max(1, int(impressions / freq))
            ctr = ad.base_ctr * (CTR_FATIGUE_FLOOR + (1 - CTR_FATIGUE_FLOOR) * math.exp(-ad.fatigue * age))
            ctr *= r.uniform(0.85, 1.15)
            link_clicks = r.binomialvariate(impressions, min(ctr, 1.0)) if impressions else 0
            other_clicks = r.binomialvariate(impressions, 0.004) if impressions else 0
            if adset.destination == "WEBSITE":
                lpv = r.binomialvariate(link_clicks, r.uniform(0.75, 0.90)) if link_clicks else 0
                leads = r.binomialvariate(lpv, ad.cvr) if lpv else 0
            else:
                lpv = 0
                leads = r.binomialvariate(link_clicks, ad.cvr) if link_clicks else 0
            out[ad.id] = {
                "spend": spend, "impressions": impressions, "reach": min(reach, impressions),
                "link_clicks": link_clicks, "clicks": link_clicks + other_clicks,
                "landing_page_views": lpv, "leads_final": leads,
            }
        return out

    def _pixel_leads_reported(self, ad_id: str, d: date, leads_final: int, lag: int) -> int:
        """Quantos leads de pixel do dia `d` já estão atribuídos `lag` dias depois.

        Cada lead recebe um atraso de atribuição próprio (determinístico), sorteado
        para seguir a curva PIXEL_MATURITY_BY_LAG. O número reportado só cresce com o tempo.
        """
        reported = 0
        for i in range(leads_final):
            u = _rng(self.seed, "delay", ad_id, d, i).random()
            delay = next((k for k, frac in sorted(PIXEL_MATURITY_BY_LAG.items()) if u < frac), 7)
            reported += delay <= lag
        return reported

    def insights(self, since: date, until: date) -> Iterator[dict]:
        until = min(until, self.as_of)
        d = since
        while d <= until:
            lag = (self.as_of - d).days
            for adset in self._adsets:
                camp = self._campaign_by_id[adset.campaign_id]
                for ad_id, m in self._adset_day(adset.id, d).items():
                    if m["impressions"] == 0:
                        continue  # a Meta não devolve linha para anúncio sem entrega
                    ad = next(a for a in self._ads_by_adset[adset.id] if a.id == ad_id)
                    actions: dict[str, int] = {"link_click": m["link_clicks"]}
                    if adset.destination == "WEBSITE":
                        pixel_leads = self._pixel_leads_reported(ad_id, d, m["leads_final"], lag)
                        actions["landing_page_view"] = m["landing_page_views"]
                        actions["offsite_conversion.fb_pixel_lead"] = pixel_leads
                        actions["lead"] = pixel_leads
                    else:
                        actions["onsite_conversion.lead_grouped"] = m["leads_final"]
                        actions["lead"] = m["leads_final"]
                    row = {
                        "account_id": ACCOUNT_ID, "account_currency": "BRL",
                        "campaign_id": camp.id, "campaign_name": camp.name,
                        "adset_id": adset.id, "adset_name": adset.name,
                        "ad_id": ad.id, "ad_name": ad.name,
                        "date_start": d.isoformat(), "date_stop": d.isoformat(),
                        "spend": f"{m['spend']:.2f}", "impressions": str(m["impressions"]),
                        "reach": str(m["reach"]), "frequency": f"{m['impressions'] / m['reach']:.6f}",
                        "clicks": str(m["clicks"]), "inline_link_clicks": str(m["link_clicks"]),
                        # A Meta omite tipos de ação com valor zero.
                        "actions": [
                            {"action_type": k, "value": str(v)} for k, v in actions.items() if v > 0
                        ],
                    }
                    if not row["actions"]:
                        del row["actions"]
                    yield row
            d += timedelta(days=1)

    # ------------------------------------------------------------------ leads
    def leads(self, since: date) -> Iterator[dict]:
        last_day = self.as_of - timedelta(days=1)  # só dias completos
        for adset in self._adsets:
            if adset.destination != "ON_AD":
                continue  # leads de landing page ficam no site/CRM, não na API de leads
            for ad in self._ads_by_adset.get(adset.id, []):
                d = max(since, ad.launch)
                while d <= min(last_day, ad.end - timedelta(days=1)):
                    n = self._adset_day(adset.id, d).get(ad.id, {}).get("leads_final", 0)
                    for i in range(n):
                        yield self._lead(adset, ad, d, i)
                    d += timedelta(days=1)

    def _lead(self, adset: AdsetSpec, ad: AdSpec, d: date, i: int) -> dict:
        r = _rng(self.seed, "lead", ad.id, d, i)
        local_dt = datetime.combine(d, time(0), tzinfo=ACCOUNT_TZ) + timedelta(seconds=r.randint(0, 86399))
        first, last = r.choice(FIRST_NAMES), r.choice(LAST_NAMES)
        email = f"{first}.{last}{r.randint(1, 999)}@exemplo.com.br".lower()
        phone = f"+55119{r.randint(10000000, 99999999)}"
        return {
            "id": _meta_id("8", self.seed, ad.id, d, i),
            # Leads vêm em UTC; métricas diárias vêm no fuso da conta.
            "created_time": local_dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S+0000"),
            "ad_id": ad.id, "adset_id": adset.id, "campaign_id": ad.campaign_id,
            "form_id": adset.form_id, "platform": r.choice(["fb", "ig"]), "is_organic": False,
            "field_data": [
                {"name": "full_name", "values": [f"{first} {last}"]},
                {"name": "email", "values": [email]},
                {"name": "phone_number", "values": [phone]},
                {"name": "interesse", "values": [r.choice(INTERESTS)]},
            ],
        }

    # ------------------------------------------------------------------ vendas (Greenn)
    def vendas(self, since: date) -> Iterator[dict]:
        """Vendas no formato de um webhook de plataforma de pagamento (inspirado na Greenn).

        Três origens, como na vida real:
        - lead de formulário que comprou depois: só dá para ligar ao anúncio pelo e-mail/telefone;
        - lead de landing page: a venda chega com UTM (utm_content = id do anúncio);
        - venda orgânica (perfil, stories, lives): sem UTM e sem lead correspondente.
        A chance de um lead comprar é a qualidade oculta do anúncio (o anúncio "isca" quase nunca vende).
        """
        last_day = self.as_of - timedelta(days=1)
        lead_since = since - timedelta(days=JANELA_COMPRA_DIAS)
        for adset in self._adsets:
            for ad in self._ads_by_adset.get(adset.id, []):
                d = max(lead_since, ad.launch)
                while d <= min(last_day, ad.end - timedelta(days=1)):
                    n = self._adset_day(adset.id, d).get(ad.id, {}).get("leads_final", 0)
                    for i in range(n):
                        venda = self._venda_de_lead(adset, ad, d, i)
                        if venda and since <= venda["_data_local"] <= last_day:
                            venda.pop("_data_local")
                            yield venda
                    d += timedelta(days=1)
        d = since
        while d <= last_day:
            r = _rng(self.seed, "organico", d)
            for j in range(r.randint(2, 6)):
                yield self._venda(
                    _meta_id("7", self.seed, "org", d, j), d, _rng(self.seed, "organico", d, j),
                    email=None, phone=None, utm_content=None,
                )
            d += timedelta(days=1)

    def _venda_de_lead(self, adset: AdsetSpec, ad: AdSpec, d: date, i: int) -> dict | None:
        kind = "form" if adset.destination == "ON_AD" else "lp"
        r = _rng(self.seed, "venda", kind, ad.id, d, i)
        if r.random() >= ad.lead_quality:
            return None
        dia_venda = d + timedelta(days=r.randint(0, JANELA_COMPRA_DIAS))
        if kind == "form":
            lead = self._lead(adset, ad, d, i)
            campos = {f["name"]: f["values"][0] for f in lead["field_data"]}
            # a compra acontece depois do cadastro: no mesmo dia, só depois da hora do lead
            hora_lead = datetime.strptime(lead["created_time"], "%Y-%m-%dT%H:%M:%S%z").astimezone(ACCOUNT_TZ)
            venda = self._venda(
                _meta_id("7", self.seed, kind, ad.id, d, i), dia_venda, r,
                email=campos["email"], phone=campos["phone_number"], utm_content=None,
                minimo=hora_lead if dia_venda == d else None,
            )
        else:
            venda = self._venda(
                _meta_id("7", self.seed, kind, ad.id, d, i), dia_venda, r,
                email=None, phone=None, utm_content=ad.id,
            )
        venda["_data_local"] = dia_venda
        return venda

    def _venda(self, venda_id: str, dia: date, r: random.Random, email: str | None,
               phone: str | None, utm_content: str | None, minimo: datetime | None = None) -> dict:
        first, last = r.choice(FIRST_NAMES), r.choice(LAST_NAMES)
        inicio = minimo or datetime.combine(dia, time(0), tzinfo=ACCOUNT_TZ)
        fim = datetime.combine(dia, time(23, 59, 59), tzinfo=ACCOUNT_TZ)
        quando = inicio + timedelta(seconds=r.randint(0, max(int((fim - inicio).total_seconds()), 0)))
        u, acumulado = r.random(), 0.0
        produto = PRODUTOS[0]
        for p in PRODUTOS:
            acumulado += p[3]
            if u < acumulado:
                produto = p
                break
        return {
            "id": venda_id,
            "status": "paid",
            "created_at": quando.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "amount": f"{produto[2]:.2f}",
            "product": {"id": produto[0], "name": produto[1]},
            "client": {
                "name": f"{first} {last}",
                "email": email or f"{first}.{last}{r.randint(1000, 9999)}@cliente.com.br".lower(),
                "cellphone": phone or f"+55119{r.randint(10000000, 99999999)}",
            },
            "utm_source": "facebook" if utm_content else None,
            "utm_content": utm_content,
        }

    # ------------------------------------------------------------------ verdade oculta
    def ground_truth_lead_quality(self) -> dict[str, float]:
        """Probabilidade real de venda por anúncio. Usada só para simular o CRM (Fase 2)."""
        return {ad.id: ad.lead_quality for ad in self._ads}
