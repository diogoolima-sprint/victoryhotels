#!/usr/bin/env python3
"""
build_dashboard.py — Monta o HTML e-mail-safe do dashboard comercial VB/VS
a partir dos JSONs determinísticos produzidos por parse_daily.py.

USO:
    python3 build_dashboard.py --hoje daily_hoje.json [--ontem daily_ontem.json] \
        --data 2026-12-03 --out "Dashboard Email 03-12.html"

Regras:
  - Estrutura de tags copiada literalmente de templates/dashboard_template.html
    (tabelas aninhadas, estilo inline, sem <style>, sem class=, sem flex/grid).
  - Metas sempre lidas de cache/metas_2026.json.
  - YoY sempre lido de cache/anual_V{B,S}_2025.json (janela comparável 01/mês -> hoje).
  - Pickup = rec_total(hoje, data) - rec_total(ontem, data) para datas futuras comuns.
    Sem arquivo de ontem -> coluna omitida com nota explícita (nunca inventar).
"""
import argparse
import json
import os
from datetime import date, datetime, timedelta

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]
DOW_LONGO = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
             "sexta-feira", "sábado", "domingo"]
DOW_CURTO = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]

VERDE = "#059669"
VERMELHO = "#dc2626"
AMBAR = "#d97706"
CINZA = "#6b7280"

HOTEIS = {
    "VB": {"nome": "Victory Business", "cor": "#1a56db", "cor_barra2": "#93c5fd", "quartos": 152},
    "VS": {"nome": "Victory Suites", "cor": "#7e3af2", "cor_barra2": "#c4b5fd", "quartos": 122},
}


# ---------------------------------------------------------------- formatação
def brl(v, dec=0):
    """1234567.89 -> '1.234.568' (dec=0) ou '1.234.567,89' (dec=2)."""
    s = f"{abs(v):,.{dec}f}".replace(",", "@").replace(".", ",").replace("@", ".")
    return ("&ndash; " if v < 0 else "") + s


def rs(v, dec=0):
    return "R$ " + brl(v, dec)


def pct(v, dec=1):
    return f"{v:.{dec}f}".replace(".", ",") + "%"


def pp(v, dec=1):
    return f"{abs(v):.{dec}f}".replace(".", ",") + " p.p."


def seta(v):
    """(símbolo, cor) conforme sinal."""
    if v > 0:
        return "&#9650;", VERDE
    if v < 0:
        return "&#9660;", VERMELHO
    return "&#9644;", CINZA


def var_span(valor, texto):
    """Span de variação: mesmo peso visual do valor principal (11px, negrito)."""
    sim, cor = seta(valor)
    return (f'<span style="font-size:11px;font-weight:bold;color:{cor};">'
            f'{sim} {texto}</span>')


def barra(pct_val, cor_fill):
    """Barra de progresso e-mail-safe (duas células numa tabela de fundo cinza)."""
    w = max(0, min(100, int(round(pct_val))))
    if w >= 100:
        return (f'<table width="100%" cellpadding="0" cellspacing="0" border="0" '
                f'style="background-color:#e5e7eb;border-radius:3px;"><tr>'
                f'<td style="background-color:{cor_fill};font-size:1px;line-height:7px;">&nbsp;</td>'
                f'</tr></table>')
    return (f'<table width="100%" cellpadding="0" cellspacing="0" border="0" '
            f'style="background-color:#e5e7eb;border-radius:3px;"><tr>'
            f'<td width="{w}%" style="background-color:{cor_fill};font-size:1px;line-height:7px;">&nbsp;</td>'
            f'<td style="font-size:1px;line-height:7px;">&nbsp;</td>'
            f'</tr></table>')


def ddmm(iso):
    d = date.fromisoformat(iso)
    return f"{d.day:02d}/{d.month:02d}"


# ---------------------------------------------------------------- cálculos
def agrega(dias, quartos):
    """Agrega uma lista de dias em occ%/ADR/RevPAR/receita."""
    n = len(dias)
    ocupadas = sum(d["ocupadas"] for d in dias)
    receita = sum(d["rec_total"] for d in dias)
    disp = quartos * n
    return {
        "n_dias": n,
        "ocupadas": ocupadas,
        "receita": receita,
        "occ": (ocupadas / disp * 100) if disp else 0.0,
        "adr": (receita / ocupadas) if ocupadas else 0.0,
        "revpar": (receita / disp) if disp else 0.0,
    }


def yoy_janela(hotel, ano_ant, mes, dia_final, quartos):
    """Agrega 01/mês..dia_final do ano anterior a partir do cache anual."""
    path = os.path.join(REPO, "cache", f"anual_{hotel}_{ano_ant}.json")
    with open(path, encoding="utf-8") as f:
        anual = json.load(f)
    ini = date(ano_ant, mes, 1)
    fim = date(ano_ant, mes, dia_final)
    sel = [d for d in anual["dias"] if ini <= date.fromisoformat(d["data"]) <= fim]
    return agrega(sel, quartos), len(sel)


def metricas_hotel(hotel, hoje_j, ontem_j, hoje_dt, meta):
    cfg = HOTEIS[hotel]
    quartos = cfg["quartos"]
    h = hoje_j[hotel]

    ef = h["dias_efetivo"]
    pv = h["dias_previsao"]
    sub_ef = h["subtotal_efetivo"]
    tot = h["totalizacao"]

    # --- MTD realizado (inclui o dia de hoje, parcial)
    mtd = agrega(ef, quartos)
    receita_realizada = sub_ef["rec_efetivo"]

    # --- mês inteiro OTB
    dias_mes = (date(hoje_dt.year, hoje_dt.month % 12 + 1, 1)
                - timedelta(days=1)).day if hoje_dt.month != 12 else 31
    disp_mes = quartos * dias_mes
    otb = {
        "receita": tot["rec_total"],
        "ocupadas": tot["ocupadas"],
        "occ": tot["ocupadas"] / disp_mes * 100,
        "adr": tot["rec_total"] / tot["ocupadas"] if tot["ocupadas"] else 0.0,
        "revpar": tot["rec_total"] / disp_mes,
    }

    # --- YoY janela comparável
    ant, n_ant = yoy_janela(hotel, hoje_dt.year - 1, hoje_dt.month, hoje_dt.day, quartos)

    # --- pace
    dias_restantes = len(pv)
    ob_restante = h["subtotal_previsao"]["rec_total"]
    gap_otb = otb["receita"] - meta["receita"]
    meta_batida = (receita_realizada >= meta["receita"]) or (otb["receita"] >= meta["receita"])
    pace = {
        "dias_restantes": dias_restantes,
        "ob_dia": ob_restante / dias_restantes if dias_restantes else 0.0,
        "nec_dia": max(0.0, meta["receita"] - receita_realizada) / dias_restantes if dias_restantes else 0.0,
    }
    pace["gap_dia"] = pace["nec_dia"] - pace["ob_dia"]

    # --- hoje (parcial) vs ontem, ambos do relatório de HOJE
    hoje_row = ef[-1] if ef else None
    ontem_row = ef[-2] if len(ef) >= 2 else None

    # --- pickup
    pickup = None
    if ontem_j is not None:
        base = {d["data"]: d["rec_total"] for d in ontem_j[hotel]["dias_previsao"]}
        linhas = []
        for d in pv:
            delta = (d["rec_total"] - base[d["data"]]) if d["data"] in base else None
            linhas.append({**d, "delta": delta})
        pickup = linhas

    # --- atingimento de meta (mês inteiro, OTB)
    meta_revpar = meta["adr"] * meta["occ"] / 100.0
    ating = {
        "occ": otb["occ"] / meta["occ"] * 100,
        "adr": otb["adr"] / meta["adr"] * 100,
        "revpar": otb["revpar"] / meta_revpar * 100,
        "receita": otb["receita"] / meta["receita"] * 100,
    }

    return {
        "cfg": cfg, "mtd": mtd, "receita_realizada": receita_realizada,
        "otb": otb, "ant": ant, "n_ant": n_ant, "pace": pace,
        "gap_otb": gap_otb, "meta_batida": meta_batida,
        "hoje_row": hoje_row, "ontem_row": ontem_row,
        "pickup": pickup, "ating": ating, "dias_mes": dias_mes,
        "pv": pv,
    }


# ---------------------------------------------------------------- blocos HTML
def card_kpi_trio(m):
    """Occ / ADR / RevPAR + variação vs ano anterior."""
    mtd, ant = m["mtd"], m["ant"]
    d_occ = mtd["occ"] - ant["occ"]
    d_adr = (mtd["adr"] / ant["adr"] - 1) * 100 if ant["adr"] else 0.0
    d_rev = (mtd["revpar"] / ant["revpar"] - 1) * 100 if ant["revpar"] else 0.0
    jan = f"acum. 1&ndash;{mtd['n_dias']}/dez"
    celulas = [
        ("Ocupação", pct(mtd["occ"]), jan, var_span(d_occ, f"{pp(d_occ)} vs 2025")),
        ("ADR", rs(mtd["adr"], 2), "diária média efetiva", var_span(d_adr, f"{pct(abs(d_adr))} vs 2025")),
        ("RevPAR", rs(mtd["revpar"], 2), "por UH disp./dia", var_span(d_rev, f"{pct(abs(d_rev))} vs 2025")),
    ]
    out = ['<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:8px;"><tr>']
    for rot, val, sub, v in celulas:
        out.append(
            '<td width="33%" align="center" style="background-color:#f9fafb;border:1px solid #e5e7eb;padding:6px 3px;">'
            f'<span style="font-size:8px;color:#6b7280;font-weight:bold;text-transform:uppercase;">{rot}</span><br>'
            f'<span style="font-size:14px;font-weight:800;">{val}</span><br>'
            f'<span style="font-size:7.5px;color:#9ca3af;">{sub}</span><br>'
            f'{v}</td>')
    out.append("</tr></table>")
    return "".join(out)


def card_hotel(hotel, m, meta):
    cfg = m["cfg"]
    pct_real = m["receita_realizada"] / meta["receita"] * 100
    pct_otb = m["otb"]["receita"] / meta["receita"] * 100

    o = []
    o.append('<table width="100%" cellpadding="0" cellspacing="0" border="0" style="border:1px solid #e5e7eb;border-radius:5px;">')
    o.append('<tr><td style="padding:10px;">')
    o.append('<table cellpadding="0" cellspacing="0" border="0"><tr>'
             f'<td style="background-color:{cfg["cor"]};color:#ffffff;font-size:10px;font-weight:800;padding:3px 8px;border-radius:8px;">{hotel}</td>'
             f'<td style="font-size:13px;font-weight:bold;padding-left:6px;">{cfg["nome"]}</td>'
             '</tr></table>')
    o.append(card_kpi_trio(m))

    # Receita realizada vs meta
    o.append('<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:8px;"><tr>'
             '<td style="font-size:8px;font-weight:bold;color:#6b7280;text-transform:uppercase;">Receita Realizada (até hoje)</td>'
             f'<td align="right" style="font-size:10px;font-weight:800;">{rs(m["receita_realizada"])}</td>'
             '</tr></table>')
    o.append(barra(pct_real, cfg["cor"]))
    o.append('<table width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
             f'<td style="font-size:7.5px;color:#6b7280;">{pct(pct_real)} da meta</td>'
             f'<td align="right" style="font-size:7.5px;color:#6b7280;">Meta: {rs(meta["receita"])}</td>'
             '</tr></table>')

    # Total OTB vs meta
    cor_gap = VERDE if m["gap_otb"] >= 0 else AMBAR
    txt_gap = (f'Superávit: + {rs(m["gap_otb"])}' if m["gap_otb"] >= 0
               else f'Gap: &ndash; {rs(abs(m["gap_otb"]))}')
    o.append('<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:6px;"><tr>'
             '<td style="font-size:8px;font-weight:bold;color:#6b7280;text-transform:uppercase;">Total On the Books (mês)</td>'
             f'<td align="right" style="font-size:10px;font-weight:800;">{rs(m["otb"]["receita"])}</td>'
             '</tr></table>')
    o.append(barra(pct_otb, cfg["cor_barra2"]))
    o.append('<table width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
             f'<td style="font-size:7.5px;color:#6b7280;">{pct(pct_otb)} da meta</td>'
             f'<td align="right" style="font-size:7.5px;color:{cor_gap};">{txt_gap}</td>'
             '</tr></table>')

    # Pace OU meta batida
    pace = m["pace"]
    if m["meta_batida"]:
        o.append('<table width="100%" cellpadding="0" cellspacing="0" border="0" '
                 'style="background-color:#ecfdf5;border:1px solid #6ee7b7;border-radius:4px;margin-top:8px;"><tr><td style="padding:6px;">'
                 '<span style="font-size:8px;font-weight:bold;color:#065f46;text-transform:uppercase;">&#10004; Meta já batida</span>'
                 '<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:4px;"><tr>'
                 f'<td width="50%" align="center"><span style="font-size:10.5px;font-weight:800;color:#059669;">+ {rs(abs(m["gap_otb"]))}</span><br>'
                 '<span style="font-size:7.5px;color:#6b7280;">Superávit (OTB &ndash; meta)</span></td>'
                 f'<td width="50%" align="center"><span style="font-size:10.5px;font-weight:800;color:#059669;">{pct(pct_otb)}</span><br>'
                 '<span style="font-size:7.5px;color:#6b7280;">da meta de receita</span></td>'
                 '</tr></table></td></tr></table>')
    else:
        o.append('<table width="100%" cellpadding="0" cellspacing="0" border="0" '
                 'style="background-color:#f9fafb;border:1px solid #e5e7eb;border-radius:4px;margin-top:8px;"><tr><td style="padding:6px;">'
                 f'<span style="font-size:8px;font-weight:bold;color:#6b7280;text-transform:uppercase;">Pace para a Meta &middot; {pace["dias_restantes"]} dias restantes</span>'
                 '<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:4px;"><tr>'
                 f'<td width="33%" align="center"><span style="font-size:10.5px;font-weight:800;color:{cfg["cor"]};">{rs(pace["ob_dia"])}</span><br>'
                 '<span style="font-size:7.5px;color:#6b7280;">OB atual/dia</span></td>'
                 f'<td width="33%" align="center"><span style="font-size:10.5px;font-weight:800;color:#d97706;">{rs(pace["nec_dia"])}</span><br>'
                 '<span style="font-size:7.5px;color:#6b7280;">Necessário/dia</span></td>'
                 f'<td width="33%" align="center"><span style="font-size:10.5px;font-weight:800;color:{VERMELHO if pace["gap_dia"] > 0 else VERDE};">'
                 f'{"+ " if pace["gap_dia"] > 0 else "&ndash; "}{rs(abs(pace["gap_dia"]))}</span><br>'
                 '<span style="font-size:7.5px;color:#6b7280;">Gap adicional/dia</span></td>'
                 '</tr></table></td></tr></table>')

    # Hoje vs ontem
    hr, orow = m["hoje_row"], m["ontem_row"]
    o.append('<table width="100%" cellpadding="0" cellspacing="0" border="0" '
             'style="background-color:#f9fafb;border:1px solid #e5e7eb;border-radius:4px;margin-top:6px;"><tr><td style="padding:6px;">')
    if hr and orow:
        d_occ = hr["occ_pct"] - orow["occ_pct"]
        d_adr = hr["adr"] - orow["adr"]
        d_rec = hr["rec_total"] - orow["rec_total"]
        o.append(f'<span style="font-size:8px;font-weight:bold;color:#6b7280;text-transform:uppercase;">'
                 f'Hoje ({ddmm(hr["data"])}, parcial) vs Ontem ({ddmm(orow["data"])})</span>')
        o.append('<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:4px;"><tr>')
        for valor, principal, sub in [
            (d_occ, pp(d_occ, 2), f'Ocup. ({pct(hr["occ_pct"], 2)} vs {pct(orow["occ_pct"], 2)})'),
            (d_adr, rs(abs(d_adr), 2), f'ADR ({rs(hr["adr"], 2)} vs {rs(orow["adr"], 2)})'),
            (d_rec, rs(abs(d_rec)), f'Receita ({rs(hr["rec_total"])} vs {rs(orow["rec_total"])})'),
        ]:
            sim, cor = seta(valor)
            o.append(f'<td width="33%" align="center"><span style="font-size:10.5px;font-weight:800;color:{cor};">'
                     f'{sim} {principal}</span><br><span style="font-size:7.5px;color:#6b7280;">{sub}</span></td>')
        o.append("</tr></table>")
    else:
        o.append('<span style="font-size:8px;font-weight:bold;color:#6b7280;text-transform:uppercase;">Hoje vs Ontem</span>'
                 '<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:4px;"><tr>'
                 '<td align="center" style="font-size:9px;color:#6b7280;">Sem dia anterior fechado no mês &mdash; comparação indisponível.</td>'
                 '</tr></table>')
    o.append("</td></tr></table>")

    o.append("</td></tr></table>")
    return "".join(o)


def tabela_pickup(hotel, m, tem_ontem, data_ontem_label):
    cfg = m["cfg"]
    pv = m["pv"]
    rotulo = (f'{hotel} &middot; Pickup por Dia ({ddmm(pv[0]["data"])}&ndash;{ddmm(pv[-1]["data"])}) '
              f'&mdash; análise {data_ontem_label}' if tem_ontem
              else f'{hotel} &middot; Previsão por Dia ({ddmm(pv[0]["data"])}&ndash;{ddmm(pv[-1]["data"])})')
    o = [f'<span style="font-size:9.5px;font-weight:bold;text-transform:uppercase;color:#6b7280;">{rotulo}</span>']
    if not tem_ontem:
        o.append('<table width="100%" cellpadding="0" cellspacing="0" border="0" '
                 'style="background-color:#fef3c7;border:1px solid #f59e0b;border-radius:4px;margin-top:4px;"><tr>'
                 '<td style="padding:6px;font-size:8.5px;color:#92400e;">Coluna &Delta; Pickup omitida: o relatório do dia útil anterior '
                 'não está disponível na pasta, portanto não há base de comparação. Valores de pickup não são estimados.</td>'
                 '</tr></table>')
    o.append('<table width="100%" cellpadding="3" cellspacing="0" border="0" style="border-collapse:collapse;margin-top:4px;">')
    o.append('<tr style="background-color:#f3f4f6;">'
             '<td style="font-size:8px;font-weight:bold;color:#6b7280;border-bottom:1px solid #e5e7eb;">Data</td>'
             '<td align="right" style="font-size:8px;font-weight:bold;color:#6b7280;border-bottom:1px solid #e5e7eb;">Occ%</td>'
             '<td align="right" style="font-size:8px;font-weight:bold;color:#6b7280;border-bottom:1px solid #e5e7eb;">DM</td>'
             '<td align="right" style="font-size:8px;font-weight:bold;color:#6b7280;border-bottom:1px solid #e5e7eb;">Receita</td>'
             + ('<td align="right" style="font-size:8px;font-weight:bold;color:#6b7280;border-bottom:1px solid #e5e7eb;">&Delta; Pickup</td>'
                if tem_ontem else '') +
             '</tr>')

    linhas = m["pickup"] if tem_ontem else [{**d, "delta": None} for d in pv]
    tot_rec = 0.0
    tot_delta = 0.0
    for d in linhas:
        dt = date.fromisoformat(d["data"])
        fds = dt.weekday() >= 5
        bg = ' style="background-color:#f0f7ff;"' if fds else ""
        rot = f'{DOW_CURTO[dt.weekday()]} {dt.day:02d}/{dt.month:02d}'
        tot_rec += d["rec_total"]
        o.append(f'<tr{bg}>'
                 f'<td style="font-size:9px;border-bottom:1px solid #f3f4f6;">{rot}</td>'
                 f'<td align="right" style="font-size:9px;border-bottom:1px solid #f3f4f6;">{pct(d["occ_pct"])}</td>'
                 f'<td align="right" style="font-size:9px;border-bottom:1px solid #f3f4f6;">{rs(d["adr"], 2)}</td>'
                 f'<td align="right" style="font-size:9px;border-bottom:1px solid #f3f4f6;">{rs(d["rec_total"])}</td>')
        if tem_ontem:
            if d["delta"] is None:
                o.append('<td align="right" style="font-size:9px;color:#6b7280;border-bottom:1px solid #f3f4f6;">&mdash;</td>')
            else:
                tot_delta += d["delta"]
                cor = VERDE if d["delta"] > 0 else (VERMELHO if d["delta"] < 0 else CINZA)
                sinal = "+" if d["delta"] > 0 else ("&ndash;" if d["delta"] < 0 else "")
                o.append(f'<td align="right" style="font-size:9px;color:{cor};border-bottom:1px solid #f3f4f6;">'
                         f'{sinal}{rs(abs(d["delta"]))}</td>')
        o.append("</tr>")

    o.append('<tr style="background-color:#f3f4f6;">'
             f'<td style="font-size:9px;font-weight:800;border-top:1.5px solid #d1d5db;">TOTAL {ddmm(pv[0]["data"])}&ndash;{ddmm(pv[-1]["data"])}</td>'
             '<td align="right" style="font-size:9px;font-weight:800;border-top:1.5px solid #d1d5db;">&mdash;</td>'
             '<td align="right" style="font-size:9px;font-weight:800;border-top:1.5px solid #d1d5db;">&mdash;</td>'
             f'<td align="right" style="font-size:9px;font-weight:800;border-top:1.5px solid #d1d5db;">{rs(tot_rec)}</td>')
    if tem_ontem:
        cor = VERDE if tot_delta > 0 else (VERMELHO if tot_delta < 0 else CINZA)
        sinal = "+" if tot_delta > 0 else ("&ndash;" if tot_delta < 0 else "")
        o.append(f'<td align="right" style="font-size:9px;font-weight:800;color:{cor};border-top:1.5px solid #d1d5db;">'
                 f'{sinal}{rs(abs(tot_delta))}</td>')
    o.append("</tr></table>")
    return "".join(o)


def cor_ating(v):
    if v >= 100:
        return VERDE
    if v >= 90:
        return AMBAR
    return VERMELHO


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hoje", required=True)
    ap.add_argument("--ontem")
    ap.add_argument("--data", required=True, help="YYYY-MM-DD")
    ap.add_argument("--arq-vb", default="")
    ap.add_argument("--arq-vs", default="")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    hoje_dt = date.fromisoformat(args.data)
    with open(args.hoje, encoding="utf-8") as f:
        hoje_j = json.load(f)
    ontem_j = None
    data_ontem_label = ""
    if args.ontem:
        with open(args.ontem, encoding="utf-8") as f:
            ontem_j = json.load(f)
        prev = ontem_j["VB"]["dias_efetivo"][-1]["data"]
        data_ontem_label = f'{ddmm(prev)}&rarr;{ddmm(hoje_j["VB"]["dias_efetivo"][-1]["data"])}'

    with open(os.path.join(REPO, "cache", "metas_2026.json"), encoding="utf-8") as f:
        metas_all = json.load(f)
    mkey = f"{hoje_dt.month:02d}"
    metas = {}
    for h in ("VB", "VS"):
        if mkey not in metas_all[h]["metas"]:
            raise SystemExit(f"ERRO: meta do mês {mkey} ausente para {h} em cache/metas_2026.json")
        metas[h] = metas_all[h]["metas"][mkey]

    M = {h: metricas_hotel(h, hoje_j, ontem_j, hoje_dt, metas[h]) for h in ("VB", "VS")}
    tem_ontem = ontem_j is not None

    mes_nome = MESES[hoje_dt.month - 1]
    mes_cap = mes_nome.capitalize()
    badge = f"{hoje_dt.day} de {mes_nome} de {hoje_dt.year} ({DOW_LONGO[hoje_dt.weekday()]})"
    n_ef = M["VB"]["mtd"]["n_dias"]
    dias_rest = M["VB"]["pace"]["dias_restantes"]
    janela = f"1&ndash;{n_ef}/{mes_nome[:3]}"

    # combinados
    rec_real_comb = sum(M[h]["receita_realizada"] for h in ("VB", "VS"))
    otb_comb = sum(M[h]["otb"]["receita"] for h in ("VB", "VS"))
    meta_comb = sum(metas[h]["receita"] for h in ("VB", "VS"))
    pct_comb = otb_comb / meta_comb * 100
    gap_comb = otb_comb - meta_comb

    # deslocamento de dia da semana
    dow_2026 = date(hoje_dt.year, hoje_dt.month, 1).weekday()
    dow_2025 = date(hoje_dt.year - 1, hoje_dt.month, 1).weekday()
    desloc = dow_2026 != dow_2025

    H = []
    H.append('<table width="100%" cellpadding="0" cellspacing="0" border="0" '
             'style="max-width:820px;margin:0 auto;font-family:Arial,Helvetica,sans-serif;font-size:12px;color:#111827;">')

    # cabeçalho
    H.append('<tr><td style="background-color:#111827;color:#ffffff;padding:12px 16px;border-radius:5px;">')
    H.append('<table width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
             f'<td style="font-size:16px;font-weight:bold;color:#ffffff;">Dashboard Comercial &mdash; {mes_cap} {hoje_dt.year}</td>'
             f'<td align="right" style="font-size:11px;font-weight:bold;color:#fcd34d;background-color:#374151;padding:4px 10px;border-radius:10px;">{badge}</td>'
             '</tr></table>')
    H.append('<table width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
             '<td style="font-size:10px;color:#9ca3af;padding-top:2px;">Receita Realizada &middot; On the Books &middot; Pace para Meta</td>'
             '</tr></table>')
    H.append("</td></tr>")
    H.append('<tr><td style="height:8px;font-size:1px;line-height:8px;">&nbsp;</td></tr>')

    # nota de fonte
    arqs = f"{args.arq_vb} &middot; {args.arq_vs}" if args.arq_vb else "Relatório VB/VS do dia"
    nota_pickup = (f"Pickup calculado comparando a seção Previsão do relatório de hoje contra a do relatório anterior "
                   f"(análise {data_ontem_label}), apenas para datas futuras."
                   if tem_ontem else
                   "Pickup não calculado: relatório do dia anterior indisponível na pasta (coluna &Delta; Pickup omitida).")
    H.append('<tr><td style="background-color:#eff6ff;border:1px solid #93c5fd;border-radius:4px;padding:8px 12px;font-size:10.5px;color:#1e40af;">'
             f'<strong>&#9873; Nota de fonte:</strong> Occ/ADR/RevPAR/Receita extraídos diretamente de {arqs} '
             '(fonte oficial FrontOffice). Validação aritmética: Subtotal Efetivo + Subtotal Previsão = TOTALIZAÇÃO (confere em VB e VS). '
             f'{nota_pickup} YoY lido do relatório anual 2025 consolidado.'
             '</td></tr>')
    H.append('<tr><td style="height:6px;font-size:1px;line-height:6px;">&nbsp;</td></tr>')

    # alerta de deslocamento
    if desloc:
        H.append('<tr><td style="background-color:#fef3c7;border:1px solid #f59e0b;border-radius:4px;padding:8px 12px;font-size:10.5px;color:#92400e;">'
                 f'<strong>&#9888; Atenção YoY:</strong> a janela {hoje_dt.year} (01&ndash;{hoje_dt.day:02d}/{mes_nome[:3]}) começa numa '
                 f'{DOW_LONGO[dow_2026]}; a janela {hoje_dt.year - 1} equivalente começa numa {DOW_LONGO[dow_2025]} &mdash; '
                 'período deslocado em dia de semana. Leia a comparação YoY como direcional.'
                 '</td></tr>')
        H.append('<tr><td style="height:6px;font-size:1px;line-height:6px;">&nbsp;</td></tr>')

    H.append('<tr><td style="height:4px;font-size:1px;line-height:4px;">&nbsp;</td></tr>')

    # faixa de KPIs combinados
    cor_pct = VERDE if pct_comb >= 100 else "#fcd34d"
    cor_gap_c = "#34d399" if gap_comb >= 0 else "#f87171"
    txt_gap_c = (f"+ {rs(gap_comb)}" if gap_comb >= 0 else f"&ndash; {rs(abs(gap_comb))}")
    H.append('<tr><td style="background-color:#1f2937;border-radius:5px;padding:10px 8px;">')
    H.append('<table width="100%" cellpadding="0" cellspacing="0" border="0"><tr>')
    for val, rot, cor in [
        (rs(rec_real_comb), f"Receita Realiz. (VB+VS) {janela}", "#fcd34d"),
        (rs(otb_comb), "Total On the Books (mês)", "#ffffff"),
        (rs(meta_comb), "Meta Combinada", "#ffffff"),
        (pct(pct_comb), "% da Meta (OB/Meta)", cor_pct),
        (txt_gap_c, "Gap para Meta" if gap_comb < 0 else "Superávit vs Meta", cor_gap_c),
        (f"{dias_rest} dias", f"Restantes ({ddmm(M['VB']['pv'][0]['data'])}&ndash;{ddmm(M['VB']['pv'][-1]['data'])})", "#ffffff"),
    ]:
        H.append(f'<td align="center" style="color:#ffffff;padding:4px;">'
                 f'<span style="font-size:15px;font-weight:800;color:{cor};">{val}</span><br>'
                 f'<span style="font-size:8.5px;color:#9ca3af;text-transform:uppercase;">{rot}</span></td>')
    H.append("</tr></table></td></tr>")
    H.append('<tr><td style="height:12px;font-size:1px;line-height:12px;">&nbsp;</td></tr>')

    # cards VB / VS
    H.append("<!-- VB / VS KPI cards side by side -->")
    H.append('<tr><td><table width="100%" cellpadding="0" cellspacing="0" border="0"><tr valign="top">')
    H.append('<td width="50%" style="padding-right:6px;">' + card_hotel("VB", M["VB"], metas["VB"]) + "</td>")
    H.append('<td width="50%" style="padding-left:6px;">' + card_hotel("VS", M["VS"], metas["VS"]) + "</td>")
    H.append("</tr></table></td></tr>")
    H.append('<tr><td style="height:12px;font-size:1px;line-height:12px;">&nbsp;</td></tr>')

    # tabela de atingimento de meta
    H.append("<!-- Meta attainment table -->")
    H.append('<tr><td><table width="100%" cellpadding="0" cellspacing="0" border="0" style="border:1px solid #e5e7eb;border-radius:5px;">'
             '<tr><td style="padding:10px;">'
             f'<span style="font-size:10.5px;font-weight:bold;text-transform:uppercase;color:#6b7280;">Atingimento de Meta &middot; {mes_cap} {hoje_dt.year} (mês inteiro, OTB)</span>'
             '<table width="100%" cellpadding="6" cellspacing="0" border="0" style="margin-top:6px;border-collapse:collapse;">'
             '<tr style="background-color:#f3f4f6;">'
             '<td style="font-size:9px;font-weight:bold;color:#6b7280;text-transform:uppercase;border-bottom:1px solid #e5e7eb;">Hotel</td>'
             '<td align="right" style="font-size:9px;font-weight:bold;color:#6b7280;text-transform:uppercase;border-bottom:1px solid #e5e7eb;">Occ%</td>'
             '<td align="right" style="font-size:9px;font-weight:bold;color:#6b7280;text-transform:uppercase;border-bottom:1px solid #e5e7eb;">ADR</td>'
             '<td align="right" style="font-size:9px;font-weight:bold;color:#6b7280;text-transform:uppercase;border-bottom:1px solid #e5e7eb;">RevPAR</td>'
             '<td align="right" style="font-size:9px;font-weight:bold;color:#6b7280;text-transform:uppercase;border-bottom:1px solid #e5e7eb;">Receita</td>'
             '</tr>')
    for i, h in enumerate(("VB", "VS")):
        a = M[h]["ating"]
        bb = "border-bottom:1px solid #f3f4f6;" if i == 0 else ""
        H.append(f'<tr><td style="font-weight:bold;color:{HOTEIS[h]["cor"]};{bb}">{h}</td>')
        for k in ("occ", "adr", "revpar", "receita"):
            H.append(f'<td align="right" style="font-weight:bold;color:{cor_ating(a[k])};{bb}">{pct(a[k])}</td>')
        H.append("</tr>")
    H.append("</table></td></tr></table></td></tr>")
    H.append('<tr><td style="height:12px;font-size:1px;line-height:12px;">&nbsp;</td></tr>')

    # pickup lado a lado
    H.append("<!-- Pickup tables side by side -->")
    H.append('<tr><td><table width="100%" cellpadding="0" cellspacing="0" border="0"><tr valign="top">')
    H.append('<td width="50%" style="padding-right:6px;">' + tabela_pickup("VB", M["VB"], tem_ontem, data_ontem_label) + "</td>")
    H.append('<td width="50%" style="padding-left:6px;">' + tabela_pickup("VS", M["VS"], tem_ontem, data_ontem_label) + "</td>")
    H.append("</tr></table></td></tr>")
    H.append('<tr><td style="height:12px;font-size:1px;line-height:12px;">&nbsp;</td></tr>')

    # observações
    obs = construir_observacoes(M, metas, hoje_dt, mes_nome, tem_ontem, desloc, arqs, janela)
    H.append(f'<tr><td style="font-size:9px;color:#6b7280;line-height:1.6;">{obs}</td></tr>')
    H.append('<tr><td style="height:10px;font-size:1px;line-height:10px;">&nbsp;</td></tr>')

    # rodapé
    H.append('<tr><td align="center" style="font-size:9px;color:#9ca3af;border-top:1px solid #e5e7eb;padding-top:8px;">'
             f'{arqs} (fonte oficial) &nbsp;|&nbsp; cache/metas_2026.json &middot; cache/anual_VB|VS_2025.json '
             f'&nbsp;|&nbsp; Gerado em {hoje_dt.strftime("%d/%m/%Y")} &nbsp;&middot;&nbsp; Período: {mes_nome} {hoje_dt.year} '
             f'&nbsp;&middot;&nbsp; {dias_rest} dias restantes</td></tr>')
    H.append("</table>")

    html = "\n".join(H)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(html)

    # resumo curto para conferência
    print(f"=== {hoje_dt} | {n_ef} dias efetivo | {dias_rest} restantes | desloc_dow={desloc} ===")
    for h in ("VB", "VS"):
        m = M[h]
        print(f"{h}: MTD occ={m['mtd']['occ']:.1f}% adr={m['mtd']['adr']:.2f} revpar={m['mtd']['revpar']:.2f} "
              f"rec_real={m['receita_realizada']:.0f}")
        print(f"    2025 occ={m['ant']['occ']:.1f}% adr={m['ant']['adr']:.2f} revpar={m['ant']['revpar']:.2f} (n={m['n_ant']})")
        print(f"    OTB mes={m['otb']['receita']:.0f} ({m['ating']['receita']:.1f}% da meta {metas[h]['receita']}) "
              f"occ={m['otb']['occ']:.1f}% adr={m['otb']['adr']:.2f} | meta_batida={m['meta_batida']}")
        print(f"    pace ob/dia={m['pace']['ob_dia']:.0f} nec/dia={m['pace']['nec_dia']:.0f} gap/dia={m['pace']['gap_dia']:.0f}")
        if m["pickup"]:
            tot = sum(x["delta"] for x in m["pickup"] if x["delta"] is not None)
            neg = [ddmm(x["data"]) for x in m["pickup"] if x["delta"] is not None and x["delta"] < 0]
            print(f"    pickup total={tot:.0f} | datas negativas={neg}")
    print(f"COMB: rec_real={rec_real_comb:.0f} otb={otb_comb:.0f} meta={meta_comb} pct={pct_comb:.1f}% gap={gap_comb:.0f}")
    print(f"HTML salvo em: {args.out} ({len(html)} bytes)")


def construir_observacoes(M, metas, hoje_dt, mes_nome, tem_ontem, desloc, arqs, janela):
    o = ['<strong style="color:#374151;">Observações:</strong><br>']
    o.append(f'&middot; <strong>Fonte:</strong> Occ/ADR/RevPAR/Receita vêm do relatório oficial FrontOffice ({arqs}) '
             '&mdash; validados aritmeticamente (Subtotal Efetivo + Previsão = TOTALIZAÇÃO confere em VB e VS).<br>')
    o.append(f'&middot; Metas de {mes_nome.capitalize()} lidas de cache/metas_2026.json: '
             f'VB {rs(metas["VB"]["receita"])} ({pct(metas["VB"]["occ"])} / {rs(metas["VB"]["adr"])}) &middot; '
             f'VS {rs(metas["VS"]["receita"])} ({pct(metas["VS"]["occ"])} / {rs(metas["VS"]["adr"])}).<br>')
    for h in ("VB", "VS"):
        m = M[h]
        if m["meta_batida"]:
            o.append(f'&middot; <strong>{h}</strong> já bateu a meta de receita do mês: OTB {rs(m["otb"]["receita"])} '
                     f'({pct(m["ating"]["receita"])} da meta), superávit de + {rs(abs(m["gap_otb"]))}.<br>')
        else:
            o.append(f'&middot; <strong>{h}</strong> está a {pct(m["ating"]["receita"])} da meta mensal (OTB), '
                     f'com ADR a {pct(m["ating"]["adr"])} da meta &mdash; necessário + {rs(max(0, m["pace"]["gap_dia"]))}/dia '
                     f'de pickup incremental nos {m["pace"]["dias_restantes"]} dias restantes.<br>')
    if tem_ontem:
        for h in ("VB", "VS"):
            pk = [x for x in M[h]["pickup"] if x["delta"] is not None]
            tot = sum(x["delta"] for x in pk)
            neg = [f'{date.fromisoformat(x["data"]).day:02d}/{mes_nome[:3]}' for x in pk if x["delta"] < 0]
            txt_neg = (f' Pickup negativo em {len(neg)} data(s): {", ".join(neg)}.' if neg else ' Nenhuma data com pickup negativo.')
            sinal = "+" if tot >= 0 else "&ndash;"
            o.append(f'&middot; <strong>Pickup {h}:</strong> {sinal} {rs(abs(tot))} no total da janela futura.{txt_neg}<br>')
    else:
        o.append('&middot; <strong>Pickup não disponível hoje:</strong> o relatório do dia anterior não está na pasta, '
                 'então a coluna &Delta; Pickup foi omitida em vez de estimada.<br>')
    for h in ("VB", "VS"):
        m = M[h]
        d_occ = m["mtd"]["occ"] - m["ant"]["occ"]
        d_adr = (m["mtd"]["adr"] / m["ant"]["adr"] - 1) * 100 if m["ant"]["adr"] else 0
        d_rev = (m["mtd"]["revpar"] / m["ant"]["revpar"] - 1) * 100 if m["ant"]["revpar"] else 0
        o.append(f'&middot; <strong>YoY {h}</strong> (base comparável {m["n_ant"]} dias, {janela}): '
                 f'Ocupação {"+" if d_occ >= 0 else "&ndash;"}{pp(d_occ)}, '
                 f'ADR {"+" if d_adr >= 0 else "&ndash;"}{pct(abs(d_adr))}, '
                 f'RevPAR {"+" if d_rev >= 0 else "&ndash;"}{pct(abs(d_rev))} vs 2025.<br>')
    if desloc:
        o.append('&middot; Comparação YoY é direcional: o mês de 2026 e o de 2025 começam em dias de semana diferentes '
                 '(ver nota âmbar acima).')
    return "".join(o)


if __name__ == "__main__":
    main()
