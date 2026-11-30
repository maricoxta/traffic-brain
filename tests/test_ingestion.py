from datetime import date

from ingestion.pipeline import anonymize_lead, insights_window, normalize_phone
from ingestion.sources.synthetic import SyntheticSource

AS_OF = date(2026, 11, 20)


# ---------------------------------------------------------------- janela de carga
def test_first_run_backfills():
    assert insights_window(AS_OF, None, 28, 90) == (date(2026, 8, 22), date(2026, 11, 19))


def test_regular_run_reprocesses_lookback():
    since, until = insights_window(AS_OF, date(2026, 11, 18), 28, 90)
    assert (since, until) == (date(2026, 10, 23), date(2026, 11, 19))


def test_gap_longer_than_lookback_resumes_where_it_stopped():
    since, _ = insights_window(AS_OF, date(2026, 9, 1), 28, 90)
    assert since == date(2026, 9, 2)


# ---------------------------------------------------------------- fonte sintética
def test_synthetic_matches_meta_contract():
    row = next(SyntheticSource(42, AS_OF).insights(date(2026, 11, 10), date(2026, 11, 10)))
    for f in ("spend", "impressions", "reach", "clicks", "inline_link_clicks"):
        assert isinstance(row[f], str), f"{f} deve vir como string, como na Meta"
    assert all(int(a["value"]) > 0 for a in row.get("actions", [])), "Meta omite ações zeradas"


def test_synthetic_is_deterministic():
    a = list(SyntheticSource(42, AS_OF).insights(date(2026, 11, 1), date(2026, 11, 5)))
    b = list(SyntheticSource(42, AS_OF).insights(date(2026, 11, 1), date(2026, 11, 5)))
    assert a == b


def _pixel_leads_by_day(as_of: date) -> dict[str, int]:
    out: dict[str, int] = {}
    for row in SyntheticSource(42, as_of).insights(date(2026, 11, 1), date(2026, 11, 15)):
        for a in row.get("actions", []):
            if a["action_type"] == "offsite_conversion.fb_pixel_lead":
                out[row["date_start"]] = out.get(row["date_start"], 0) + int(a["value"])
    return out


def test_pixel_leads_only_grow_with_time():
    early, late = _pixel_leads_by_day(date(2026, 11, 16)), _pixel_leads_by_day(date(2026, 11, 30))
    assert all(late.get(d, 0) >= n for d, n in early.items())
    assert sum(late.values()) > sum(early.values()), "dias recentes devem ganhar conversões atrasadas"


def test_spend_only_depends_on_day_not_on_run_date():
    def spend(as_of):
        return {
            (r["ad_id"], r["date_start"]): r["spend"]
            for r in SyntheticSource(42, as_of).insights(date(2026, 11, 1), date(2026, 11, 10))
        }

    assert spend(date(2026, 11, 12)) == spend(date(2026, 11, 30))


# ---------------------------------------------------------------- PII
def test_anonymize_lead_removes_pii():
    lead = {
        "id": "1",
        "field_data": [
            {"name": "full_name", "values": ["Ana Silva"]},
            {"name": "email", "values": [" Ana@Exemplo.com "]},
            {"name": "phone_number", "values": ["(11) 98765-4321"]},
            {"name": "interesse", "values": ["Avaliação"]},
            {"name": "cpf", "values": ["123"]},
        ],
    }
    out = anonymize_lead(lead, allowlist=("interesse",))
    flat = str(out)
    assert "Ana" not in flat and "98765" not in flat and "123" not in flat.replace(out["id"], "")
    assert out["field_interesse"] == "Avaliação"
    # Mesma pessoa, formatos diferentes -> mesmo hash (permite cruzar com o CRM)
    same = anonymize_lead(
        {"id": "2", "field_data": [{"name": "email", "values": ["ana@exemplo.com"]}]}, ()
    )
    assert same["email_sha256"] == out["email_sha256"]


def test_normalize_phone_adds_country_code():
    assert normalize_phone("(11) 98765-4321") == "5511987654321"
    assert normalize_phone("+55 11 98765-4321") == "5511987654321"
