"""Monta a mensagem diária do perpétuo a partir das tabelas do dbt.

Formato pensado para WhatsApp ou e-mail: um resumo dos últimos 14 dias e, por anúncio,
as recomendações com a justificativa em números. Nada é executado: o sistema só sugere.

Uso:
    uv run --env-file .env python -m scripts.recomendacoes_do_dia
    uv run --env-file .env python -m scripts.recomendacoes_do_dia --schema marts_sandbox
"""

from __future__ import annotations

import argparse
from collections import OrderedDict

import psycopg2
import psycopg2.extras

from ingestion.config import Settings

ICONES = {"pausar": "⏸️", "lead_barato_sem_venda": "⚠️", "trocar_criativo": "🎨", "escalar": "🚀"}


def brl(valor) -> str:
    return "R$ " + f"{float(valor):,.0f}".replace(",", ".")


def montar_mensagem(resumo: dict, recomendacoes: list[dict]) -> str:
    data = resumo["data_referencia"].strftime("%d/%m")
    linhas = [
        f"*Perpétuo · recomendações de {data}*",
        "",
        "*Últimos 14 dias*",
        f"• Investimento: {brl(resumo['gasto_14d'])}",
        (
            f"• Vendas de anúncios: {resumo['vendas_anuncio_14d']} "
            f"(custo por venda {brl(resumo['custo_por_venda_14d'])}; "
            f"média de 28 dias {brl(resumo['meta_custo_por_venda'])})"
        ),
        f"• Vendas orgânicas: {resumo['vendas_organicas_14d']} (não entram na conta dos anúncios)",
        "",
    ]
    if not recomendacoes:
        linhas.append("Nenhuma recomendação hoje: todos os anúncios ativos estão dentro das regras. ✅")
        return "\n".join(linhas)

    por_anuncio: OrderedDict[str, list[dict]] = OrderedDict()
    for rec in recomendacoes:
        por_anuncio.setdefault(rec["ad_id"], []).append(rec)

    linhas.append(f"*{len(recomendacoes)} recomendação(ões) para {len(por_anuncio)} anúncio(s)*")
    for n, recs in enumerate(por_anuncio.values(), start=1):
        r0 = recs[0]
        linhas += ["", f"*{n}. {r0['ad_name']}*", f"_{r0['campaign_name']} › {r0['adset_name']}_"]
        for rec in recs:
            linhas.append(f"{ICONES.get(rec['regra'], '•')} *{rec['recomendacao']}*: {rec['justificativa']}")
    linhas += ["", "Responda com o número do anúncio e *sim* ou *não* (e o motivo, se quiser)."]
    return "\n".join(linhas)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--schema", default="marts", help="Schema dos marts (ex.: marts_sandbox)")
    args = parser.parse_args()
    if not args.schema.replace("_", "").isalnum():
        raise SystemExit("Nome de schema inválido.")

    settings = Settings()
    with psycopg2.connect(settings.pg_connection_string) as conn, conn.cursor(
        cursor_factory=psycopg2.extras.RealDictCursor
    ) as cur:
        cur.execute(f"select * from {args.schema}.rpt_resumo_perpetuo")
        resumo = cur.fetchone()
        # Ordem: por prioridade da regra mais urgente do anúncio, depois por gasto.
        cur.execute(
            f"""
            select *, min(prioridade) over (partition by ad_id) as prioridade_anuncio
            from {args.schema}.rpt_recomendacoes
            order by prioridade_anuncio, gasto_14d desc, ad_id, prioridade
            """
        )
        recomendacoes = cur.fetchall()
    print(montar_mensagem(resumo, recomendacoes))


if __name__ == "__main__":
    main()
