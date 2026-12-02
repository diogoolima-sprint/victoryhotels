#!/usr/bin/env python3
"""
build_metrics.py — Consolida os JSONs determinísticos (hoje, ontem, cache anual 2025,
metas) num único JSON pequeno com TODAS as métricas já calculadas para o dashboard.

USO:
  python3 build_metrics.py --hoje daily_hoje.json [--ontem daily_ontem.json] \
      --metas cache/metas_2026.json --anual-vb cache/anual_VB_2025.json \
      --anual-vs cache/anual_VS_2025.json --ref-date 2026-12-02 --out metrics.json

Não interpreta planilhas; só agrega números já extraídos.
"""
import json, argparse, calendar
from datetime import date

MESES = ["janeiro","fevereiro","março","abril","maio","junho","julho",
         "agosto","setembro","outubro","novembro","dezembro"]
MES_ABBR = ["jan","fev","mar","abr","mai","jun","jul","ago","set","out","nov","dez"]
DOW_PT = ["segunda-feira","terça-feira","quarta-feira","quinta-feira",
          "sexta-feira","sábado","domingo"]
DOW_ABBR = ["Seg","Ter","Qua","Qui","Sex","Sáb","Dom"]


def agg(dias, rooms):
    """Agrega uma lista de dias em occ%/ADR/RevPAR/receita."""
    n = len(dias)
    if n == 0:
        return None
    ocupadas = sum(d["ocupadas"] for d in dias)
    receita = round(sum(d["rec_total"] for d in dias), 2)
    disp = rooms * n
    return {
        "n_dias": n,
        "ocupadas": ocupadas,
        "receita": receita,
        "occ_pct": round(ocupadas / disp * 100, 2) if disp else 0.0,
        "adr": round(receita / ocupadas, 2) if ocupadas else 0.0,
        "revpar": round(receita / disp, 2) if disp else 0.0,
    }


def hotel_metrics(hoje_h, ontem_h, anual, meta, ref, rooms):
    ano, mes, dia = ref.year, ref.month, ref.day
    dias_no_mes = calendar.monthrange(ano, mes)[1]

    ef = hoje_h["dias_efetivo"]
    pv = hoje_h["dias_previsao"]
    sub_ef = hoje_h["subtotal_efetivo"]
    sub_pv = hoje_h["subtotal_previsao"]
    tot = hoje_h["totalizacao"]

    # --- MTD realizado (janela efetiva) ---
    mtd = agg(ef, rooms)

    # --- Mês inteiro OTB ---
    otb = {
        "receita": tot["rec_total"],
        "ocupadas": tot["ocupadas"],
        "n_dias": dias_no_mes,
        "occ_pct": round(tot["ocupadas"] / (rooms * dias_no_mes) * 100, 2),
        "adr": round(tot["rec_total"] / tot["ocupadas"], 2) if tot["ocupadas"] else 0.0,
        "revpar": round(tot["rec_total"] / (rooms * dias_no_mes), 2),
    }

    # --- YoY: mesma janela (01..dia) do ano anterior ---
    ini = f"{ano-1:04d}-{mes:02d}-01"
    fim = f"{ano-1:04d}-{mes:02d}-{dia:02d}"
    dias_ly = [d for d in anual["dias"] if ini <= d["data"] <= fim]
    ly = agg(dias_ly, rooms)

    yoy = None
    if ly and mtd:
        yoy = {
            "occ_pp": round(mtd["occ_pct"] - ly["occ_pct"], 2),
            "adr_pct": round((mtd["adr"] / ly["adr"] - 1) * 100, 1) if ly["adr"] else None,
            "revpar_pct": round((mtd["revpar"] / ly["revpar"] - 1) * 100, 1) if ly["revpar"] else None,
            "receita_pct": round((mtd["receita"] / ly["receita"] - 1) * 100, 1) if ly["receita"] else None,
            "ly": ly,
        }

    # --- Metas ---
    meta_receita = meta["receita"]
    meta_adr = meta["adr"]
    meta_occ = meta["occ"]
    meta_revpar = round(meta_adr * meta_occ / 100, 2)

    dias_restantes = dias_no_mes - len(ef)
    forecast_restante = sub_pv["rec_total"] if sub_pv else 0.0

    metas_calc = {
        "receita": meta_receita, "adr": meta_adr, "occ": meta_occ, "revpar": meta_revpar,
        "pct_realizado": round(mtd["receita"] / meta_receita * 100, 1),
        "pct_otb": round(otb["receita"] / meta_receita * 100, 1),
        "gap_otb": round(otb["receita"] - meta_receita, 2),
        "ating_occ": round(otb["occ_pct"] / meta_occ * 100, 1),
        "ating_adr": round(otb["adr"] / meta_adr * 100, 1),
        "ating_revpar": round(otb["revpar"] / meta_revpar * 100, 1),
        "ating_receita": round(otb["receita"] / meta_receita * 100, 1),
    }

    # --- Pace ---
    batida = (mtd["receita"] >= meta_receita) or (otb["receita"] >= meta_receita)
    pace = {
        "dias_restantes": dias_restantes,
        "meta_batida": batida,
        "ob_dia": round(forecast_restante / dias_restantes, 2) if dias_restantes else None,
        "necessario_dia": round((meta_receita - mtd["receita"]) / dias_restantes, 2) if dias_restantes else None,
    }
    if pace["ob_dia"] is not None and pace["necessario_dia"] is not None:
        pace["gap_dia"] = round(pace["necessario_dia"] - pace["ob_dia"], 2)
    if batida:
        base = max(mtd["receita"], otb["receita"])
        pace["superavit"] = round(base - meta_receita, 2)
        pace["superavit_base"] = "realizado" if mtd["receita"] >= meta_receita else "otb"

    # --- Hoje vs Ontem (ambos do relatório de HOJE) ---
    hvo = None
    if len(ef) >= 2:
        h, o = ef[-1], ef[-2]
        hvo = {
            "data_hoje": h["data"], "data_ontem": o["data"],
            "occ_hoje": h["occ_pct"], "occ_ontem": o["occ_pct"],
            "occ_delta": round(h["occ_pct"] - o["occ_pct"], 2),
            "adr_hoje": h["adr"], "adr_ontem": o["adr"],
            "adr_delta": round(h["adr"] - o["adr"], 2),
            "rec_hoje": h["rec_total"], "rec_ontem": o["rec_total"],
            "rec_delta": round(h["rec_total"] - o["rec_total"], 2),
        }

    # --- Pickup: previsão de hoje vs previsão de ontem, mesmas datas futuras ---
    pickup = {"disponivel": False, "nota": None, "linhas": [], "total_receita": 0.0, "total_delta": 0.0}
    prev_ontem = {}
    if ontem_h is not None:
        prev_ontem = {d["data"]: d for d in ontem_h["dias_previsao"]}
    linhas = []
    tot_rec = 0.0
    tot_delta = 0.0
    faltando = 0
    for d in pv:
        row = {
            "data": d["data"], "dow": d["dow"], "occ_pct": d["occ_pct"],
            "adr": d["adr"], "receita": d["rec_total"], "delta": None,
        }
        if d["data"] in prev_ontem:
            row["delta"] = round(d["rec_total"] - prev_ontem[d["data"]]["rec_total"], 2)
            tot_delta += row["delta"]
        else:
            faltando += 1
        tot_rec += d["rec_total"]
        linhas.append(row)
    pickup["linhas"] = linhas
    pickup["total_receita"] = round(tot_rec, 2)
    if ontem_h is None:
        pickup["nota"] = "Relatório do dia útil anterior não disponível na pasta — coluna Δ Pickup omitida."
    else:
        pickup["disponivel"] = True
        pickup["total_delta"] = round(tot_delta, 2)
        if faltando:
            pickup["nota"] = f"{faltando} data(s) futura(s) sem correspondência no relatório anterior."

    return {
        "rooms": rooms, "mtd": mtd, "otb": otb, "yoy": yoy, "metas": metas_calc,
        "pace": pace, "hoje_vs_ontem": hvo, "pickup": pickup,
        "validacao": hoje_h["validacao"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hoje", required=True)
    ap.add_argument("--ontem")
    ap.add_argument("--metas", required=True)
    ap.add_argument("--anual-vb", required=True)
    ap.add_argument("--anual-vs", required=True)
    ap.add_argument("--ref-date", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    hoje = json.load(open(a.hoje, encoding="utf-8"))
    ontem = json.load(open(a.ontem, encoding="utf-8")) if a.ontem else None
    metas = json.load(open(a.metas, encoding="utf-8"))
    anuais = {"VB": json.load(open(a.anual_vb, encoding="utf-8")),
              "VS": json.load(open(a.anual_vs, encoding="utf-8"))}

    y, m, d = (int(x) for x in a.ref_date.split("-"))
    ref = date(y, m, d)
    mkey = f"{m:02d}"

    if mkey not in metas["VB"]["metas"] or mkey not in metas["VS"]["metas"]:
        raise SystemExit(f"ERRO: metas do mês {mkey} ausentes em {a.metas} — abortando.")

    out = {
        "ref_date": a.ref_date,
        "mes_nome": MESES[m - 1], "mes_abbr": MES_ABBR[m - 1],
        "ano": y, "dia": d,
        "dias_no_mes": calendar.monthrange(y, m)[1],
        "dow_hoje": DOW_PT[ref.weekday()],
        "pickup_baseline": None,
    }
    if ontem:
        # data do último dia efetivo do relatório de ontem = data de referência de ontem
        out["pickup_baseline"] = ontem["VB"]["dias_efetivo"][-1]["data"]

    for h, rooms in (("VB", metas["VB"]["quartos"]), ("VS", metas["VS"]["quartos"])):
        out[h] = hotel_metrics(hoje[h], ontem[h] if ontem else None,
                               anuais[h], metas[h]["metas"][mkey], ref, rooms)

    # --- Combinado ---
    vb, vs = out["VB"], out["VS"]
    meta_comb = vb["metas"]["receita"] + vs["metas"]["receita"]
    otb_comb = round(vb["otb"]["receita"] + vs["otb"]["receita"], 2)
    real_comb = round(vb["mtd"]["receita"] + vs["mtd"]["receita"], 2)
    out["combinado"] = {
        "receita_realizada": real_comb,
        "otb": otb_comb,
        "meta": meta_comb,
        "pct_meta": round(otb_comb / meta_comb * 100, 1),
        "gap": round(otb_comb - meta_comb, 2),
        "dias_restantes": vb["pace"]["dias_restantes"],
    }

    # --- Alerta de deslocamento de dia da semana ---
    d1_atual = date(y, m, 1).weekday()
    d1_ly = date(y - 1, m, 1).weekday()
    out["dow_shift"] = {
        "desloca": d1_atual != d1_ly,
        "atual": DOW_PT[d1_atual], "anterior": DOW_PT[d1_ly],
        "dias": (d1_atual - d1_ly) % 7,
    }

    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"metrics salvo em {a.out}")
    print(f"VB validacao={vb['validacao']['ok']} | VS validacao={vs['validacao']['ok']}")
    print(f"combinado OTB={otb_comb:.2f} meta={meta_comb} pct={out['combinado']['pct_meta']}%")
    print(f"dow_shift={out['dow_shift']}")


if __name__ == "__main__":
    main()
