#!/usr/bin/env python3
"""
build_dashboard.py — Monta o HTML (email-safe) do dashboard comercial VB/VS
a partir dos JSONs determinísticos, usando templates/dashboard_template.html
como esqueleto estrutural.

USO:
  python3 scripts/build_dashboard.py --hoje <daily_hoje.json> [--ontem <daily_ontem.json>] \
      --data YYYY-MM-DD --out saida.html

Regras:
  - Metas SEMPRE de cache/metas_2026.json (nunca inferidas).
  - YoY SEMPRE de cache/anual_{VB,VS}_2025.json (janela 01/mês..dia de hoje).
  - Sem <style>, sem class=, sem flex/grid, sem <html>/<head>/<body>.
"""
import json, argparse, os
from datetime import date, datetime

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MESES = ["janeiro","fevereiro","março","abril","maio","junho","julho",
         "agosto","setembro","outubro","novembro","dezembro"]
MES_ABREV = ["jan","fev","mar","abr","mai","jun","jul","ago","set","out","nov","dez"]
DOW_LONGO = ["segunda-feira","terça-feira","quarta-feira","quinta-feira",
             "sexta-feira","sábado","domingo"]
DOW_CURTO = ["Seg","Ter","Qua","Qui","Sex","Sáb","Dom"]

VERDE, VERMELHO, AMBAR, CINZA = "#059669", "#dc2626", "#d97706", "#6b7280"

# ---------- formatação pt-BR ----------
def _mil(n):
    return f"{n:,.0f}".replace(",", ".")

def money(v):
    s = _mil(abs(round(v)))
    return ("&ndash; R$ " if v < 0 else "R$ ") + s

def money_compact(v):
    s = _mil(abs(round(v)))
    return ("&ndash;R$" if v < 0 else "R$") + s

def money_dec(v):
    s = f"{abs(v):,.2f}".replace(",", "@").replace(".", ",").replace("@", ".")
    return ("&ndash; R$ " if v < 0 else "R$ ") + s

def money_dec_compact(v):
    s = f"{abs(v):,.2f}".replace(",", "@").replace(".", ",").replace("@", ".")
    return ("&ndash;R$" if v < 0 else "R$") + s

def pct(v, d=1):
    return f"{v:.{d}f}".replace(".", ",") + "%"

def num(v, d=2):
    return f"{v:.{d}f}".replace(".", ",")

def sig_money(v):
    return ("+" if v >= 0 else "&ndash;") + "R$" + _mil(abs(round(v)))

# ---------- agregações ----------
def agrega(dias, rooms):
    n = len(dias)
    ocup = sum(d["ocupadas"] for d in dias)
    rec = sum(d["rec_total"] for d in dias)
    disp = rooms * n
    return {
        "n_dias": n, "ocupadas": ocup, "receita": rec,
        "occ": (ocup / disp * 100) if disp else 0.0,
        "adr": (rec / ocup) if ocup else 0.0,
        "revpar": (rec / disp) if disp else 0.0,
    }

def yoy_window(hotel, mes, dia_final, rooms):
    with open(os.path.join(REPO, "cache", f"anual_{hotel}_2025.json"), encoding="utf-8") as f:
        anual = json.load(f)
    pref = f"2025-{mes:02d}-"
    dias = [d for d in anual["dias"]
            if d["data"].startswith(pref) and int(d["data"][-2:]) <= dia_final]
    return agrega(dias, rooms)

def delta_box(valor, texto_sub, unidade, casas=2, inverter=False):
    """Retorna (cor, label) para uma variação."""
    bom = (valor < 0) if inverter else (valor > 0)
    cor = VERDE if bom else (VERMELHO if valor != 0 else CINZA)
    seta = "&#9650;" if valor > 0 else ("&#9660;" if valor < 0 else "&ndash;")
    if unidade == "pp":
        lab = f"{seta} {num(abs(valor), casas)} p.p."
    elif unidade == "pct":
        lab = f"{seta} {num(abs(valor), 1)}%"
    else:
        lab = f"{seta} {money_dec(abs(valor))[3:] if False else money_dec(abs(valor))}"
        lab = f"{seta} {money_dec(abs(valor))}"
    return cor, lab

# ---------- blocos de HTML ----------
def card_hotel(sigla, nome, cor, cor_clara, m):
    """m = dicionário de métricas já calculadas para o hotel."""
    occ_cor, occ_lab = delta_box(m["yoy_occ_pp"], "", "pp", 1)
    adr_cor, adr_lab = delta_box(m["yoy_adr_pct"], "", "pct")
    rev_cor, rev_lab = delta_box(m["yoy_revpar_pct"], "", "pct")

    # barras
    w_real = min(100, max(0, m["pct_meta_real"]))
    w_otb = min(100, max(0, m["pct_meta_otb"]))

    gap_otb = m["otb"] - m["meta_rec"]
    if gap_otb >= 0:
        gap_txt = f'<td align="right" style="font-size:7.5px;color:{VERDE};">Superávit: + {money(gap_otb)}</td>'
    else:
        gap_txt = f'<td align="right" style="font-size:7.5px;color:{AMBAR};">Gap: {money(gap_otb)}</td>'

    # box de pace OU meta batida
    if m["meta_batida"]:
        base = max(m["rec_real"], m["otb"])
        superavit = base - m["meta_rec"]
        qual = "Receita Realizada" if m["rec_real"] >= m["meta_rec"] else "Total On the Books"
        pace_box = f'''<table width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#ecfdf5;border:1px solid #6ee7b7;border-radius:4px;margin-top:8px;"><tr><td style="padding:6px;">
<span style="font-size:8px;font-weight:bold;color:#065f46;text-transform:uppercase;">&#10003; Meta já batida &middot; {qual}</span>
<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:4px;"><tr>
<td width="50%" align="center"><span style="font-size:10.5px;font-weight:800;color:{VERDE};">+ {money(superavit)}</span><br><span style="font-size:7.5px;color:#6b7280;">Superávit sobre a meta</span></td>
<td width="50%" align="center"><span style="font-size:10.5px;font-weight:800;color:{VERDE};">{pct(base / m["meta_rec"] * 100)}</span><br><span style="font-size:7.5px;color:#6b7280;">da meta do mês</span></td>
</tr></table>
</td></tr></table>'''
    else:
        gap_dia = m["nec_dia"] - m["ob_dia"]
        gap_cor = VERMELHO if gap_dia > 0 else VERDE
        gap_sinal = "+ " if gap_dia > 0 else "&ndash; "
        pace_box = f'''<table width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#f9fafb;border:1px solid #e5e7eb;border-radius:4px;margin-top:8px;"><tr><td style="padding:6px;">
<span style="font-size:8px;font-weight:bold;color:#6b7280;text-transform:uppercase;">Pace para a Meta &middot; {m["n_prev"]} dias restantes</span>
<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:4px;"><tr>
<td width="33%" align="center"><span style="font-size:10.5px;font-weight:800;color:{cor};">{money(m["ob_dia"])}</span><br><span style="font-size:7.5px;color:#6b7280;">OB atual/dia</span></td>
<td width="33%" align="center"><span style="font-size:10.5px;font-weight:800;color:{AMBAR};">{money(m["nec_dia"])}</span><br><span style="font-size:7.5px;color:#6b7280;">Necessário/dia</span></td>
<td width="33%" align="center"><span style="font-size:10.5px;font-weight:800;color:{gap_cor};">{gap_sinal}{money(abs(gap_dia))}</span><br><span style="font-size:7.5px;color:#6b7280;">Gap adicional/dia</span></td>
</tr></table>
</td></tr></table>'''

    # box hoje vs ontem
    hv = m["hoje_vs_ontem"]
    if hv is None:
        hoje_box = f'''<table width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#f9fafb;border:1px solid #e5e7eb;border-radius:4px;margin-top:6px;"><tr><td style="padding:6px;">
<span style="font-size:8px;font-weight:bold;color:#6b7280;text-transform:uppercase;">Hoje vs Ontem</span>
<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:4px;"><tr>
<td align="center" style="font-size:9px;color:#6b7280;">Sem dia anterior fechado no relatório de hoje &mdash; comparação indisponível.</td>
</tr></table>
</td></tr></table>'''
    else:
        c1, l1 = delta_box(hv["d_occ"], "", "pp", 2)
        c2, l2 = delta_box(hv["d_adr"], "", "money")
        c3, l3 = delta_box(hv["d_rec"], "", "money")
        hoje_box = f'''<table width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#f9fafb;border:1px solid #e5e7eb;border-radius:4px;margin-top:6px;"><tr><td style="padding:6px;">
<span style="font-size:8px;font-weight:bold;color:#6b7280;text-transform:uppercase;">Hoje ({hv["lab_hoje"]}, parcial) vs Ontem ({hv["lab_ontem"]})</span>
<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:4px;"><tr>
<td width="33%" align="center"><span style="font-size:10.5px;font-weight:800;color:{c1};">{l1}</span><br><span style="font-size:7.5px;color:#6b7280;">Ocup. ({pct(hv["occ_h"], 2)} vs {pct(hv["occ_o"], 2)})</span></td>
<td width="33%" align="center"><span style="font-size:10.5px;font-weight:800;color:{c2};">{l2}</span><br><span style="font-size:7.5px;color:#6b7280;">ADR ({money_dec_compact(hv["adr_h"])} vs {money_dec_compact(hv["adr_o"])})</span></td>
<td width="33%" align="center"><span style="font-size:10.5px;font-weight:800;color:{c3};">{l3}</span><br><span style="font-size:7.5px;color:#6b7280;">Receita ({money_compact(hv["rec_h"])} vs {money_compact(hv["rec_o"])})</span></td>
</tr></table>
</td></tr></table>'''

    return f'''<table width="100%" cellpadding="0" cellspacing="0" border="0" style="border:1px solid #e5e7eb;border-radius:5px;">
<tr><td style="padding:10px;">
<table cellpadding="0" cellspacing="0" border="0"><tr>
<td style="background-color:{cor};color:#ffffff;font-size:10px;font-weight:800;padding:3px 8px;border-radius:8px;">{sigla}</td>
<td style="font-size:13px;font-weight:bold;padding-left:6px;">{nome}</td>
</tr></table>
<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:8px;"><tr>
<td width="33%" align="center" style="background-color:#f9fafb;border:1px solid #e5e7eb;padding:6px 3px;">
<span style="font-size:8px;color:#6b7280;font-weight:bold;text-transform:uppercase;">Ocupação</span><br>
<span style="font-size:14px;font-weight:800;">{pct(m["occ"])}</span><br>
<span style="font-size:7.5px;color:#9ca3af;">acum. {m["janela"]}</span><br>
<span style="font-size:11px;font-weight:800;color:{occ_cor};">{occ_lab} vs 2025</span>
</td>
<td width="33%" align="center" style="background-color:#f9fafb;border:1px solid #e5e7eb;padding:6px 3px;">
<span style="font-size:8px;color:#6b7280;font-weight:bold;text-transform:uppercase;">ADR</span><br>
<span style="font-size:14px;font-weight:800;">{money_dec(m["adr"])}</span><br>
<span style="font-size:7.5px;color:#9ca3af;">diária média efetiva</span><br>
<span style="font-size:11px;font-weight:800;color:{adr_cor};">{adr_lab} vs 2025</span>
</td>
<td width="33%" align="center" style="background-color:#f9fafb;border:1px solid #e5e7eb;padding:6px 3px;">
<span style="font-size:8px;color:#6b7280;font-weight:bold;text-transform:uppercase;">RevPAR</span><br>
<span style="font-size:14px;font-weight:800;">{money_dec(m["revpar"])}</span><br>
<span style="font-size:7.5px;color:#9ca3af;">por UH disp./dia</span><br>
<span style="font-size:11px;font-weight:800;color:{rev_cor};">{rev_lab} vs 2025</span>
</td>
</tr></table>

<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:8px;"><tr>
<td style="font-size:8px;font-weight:bold;color:#6b7280;text-transform:uppercase;">Receita Realizada (até hoje)</td>
<td align="right" style="font-size:10px;font-weight:800;">{money(m["rec_real"])}</td>
</tr></table>
<table width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#e5e7eb;border-radius:3px;"><tr>
<td width="{w_real:.0f}%" style="background-color:{cor};font-size:1px;line-height:7px;">&nbsp;</td><td style="font-size:1px;line-height:7px;">&nbsp;</td>
</tr></table>
<table width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
<td style="font-size:7.5px;color:#6b7280;">{pct(m["pct_meta_real"])} da meta</td>
<td align="right" style="font-size:7.5px;color:#6b7280;">Meta: {money(m["meta_rec"])}</td>
</tr></table>

<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:6px;"><tr>
<td style="font-size:8px;font-weight:bold;color:#6b7280;text-transform:uppercase;">Total On the Books (mês)</td>
<td align="right" style="font-size:10px;font-weight:800;">{money(m["otb"])}</td>
</tr></table>
<table width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#e5e7eb;border-radius:3px;"><tr>
<td width="{w_otb:.0f}%" style="background-color:{cor_clara};font-size:1px;line-height:7px;">&nbsp;</td><td style="font-size:1px;line-height:7px;">&nbsp;</td>
</tr></table>
<table width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
<td style="font-size:7.5px;color:#6b7280;">{pct(m["pct_meta_otb"])} da meta</td>
{gap_txt}
</tr></table>

{pace_box}
{hoje_box}

</td></tr></table>'''


def tabela_pickup(sigla, m, mes_ab, tem_pickup, label_analise):
    hdr_delta = ('<td align="right" style="font-size:8px;font-weight:bold;color:#6b7280;'
                 'border-bottom:1px solid #e5e7eb;">&Delta; Pickup</td>') if tem_pickup else ""
    linhas = []
    for d in m["pickup"]:
        dt = date.fromisoformat(d["data"])
        fim_de_semana = dt.weekday() >= 5
        bg = ' style="background-color:#f0f7ff;"' if fim_de_semana else ""
        lab = f'{DOW_CURTO[dt.weekday()]} {dt.day:02d}/{dt.month:02d}'
        if tem_pickup:
            dv = d["delta"]
            dcor = VERDE if dv > 0 else (VERMELHO if dv < 0 else CINZA)
            cel_delta = (f'<td align="right" style="font-size:9px;color:{dcor};'
                         f'border-bottom:1px solid #f3f4f6;">{sig_money(dv)}</td>')
        else:
            cel_delta = ""
        linhas.append(
            f'<tr{bg}><td style="font-size:9px;border-bottom:1px solid #f3f4f6;">{lab}</td>'
            f'<td align="right" style="font-size:9px;border-bottom:1px solid #f3f4f6;">{pct(d["occ_pct"])}</td>'
            f'<td align="right" style="font-size:9px;border-bottom:1px solid #f3f4f6;">{money_dec_compact(d["adr"])}</td>'
            f'<td align="right" style="font-size:9px;border-bottom:1px solid #f3f4f6;">{money_compact(d["rec_total"])}</td>'
            f'{cel_delta}</tr>')

    tot_rec = sum(d["rec_total"] for d in m["pickup"])
    if tem_pickup:
        tot_d = sum(d["delta"] for d in m["pickup"])
        tcor = VERDE if tot_d > 0 else (VERMELHO if tot_d < 0 else CINZA)
        cel_tot_delta = (f'<td align="right" style="font-size:9px;font-weight:800;color:{tcor};'
                         f'border-top:1.5px solid #d1d5db;">{sig_money(tot_d)}</td>')
    else:
        cel_tot_delta = ""

    jan = m["janela_prev"]
    return f'''<span style="font-size:9.5px;font-weight:bold;text-transform:uppercase;color:#6b7280;">{sigla} &middot; Pickup por Dia ({jan}) &mdash; {label_analise}</span>
<table width="100%" cellpadding="3" cellspacing="0" border="0" style="border-collapse:collapse;margin-top:4px;">
<tr style="background-color:#f3f4f6;"><td style="font-size:8px;font-weight:bold;color:#6b7280;border-bottom:1px solid #e5e7eb;">Data</td><td align="right" style="font-size:8px;font-weight:bold;color:#6b7280;border-bottom:1px solid #e5e7eb;">Occ%</td><td align="right" style="font-size:8px;font-weight:bold;color:#6b7280;border-bottom:1px solid #e5e7eb;">DM</td><td align="right" style="font-size:8px;font-weight:bold;color:#6b7280;border-bottom:1px solid #e5e7eb;">Receita</td>{hdr_delta}</tr>
{chr(10).join(linhas)}
<tr style="background-color:#f3f4f6;"><td style="font-size:9px;font-weight:800;border-top:1.5px solid #d1d5db;">TOTAL {jan}</td><td align="right" style="font-size:9px;font-weight:800;border-top:1.5px solid #d1d5db;">&mdash;</td><td align="right" style="font-size:9px;font-weight:800;border-top:1.5px solid #d1d5db;">&mdash;</td><td align="right" style="font-size:9px;font-weight:800;border-top:1.5px solid #d1d5db;">{money_compact(tot_rec)}</td>{cel_tot_delta}</tr>
</table>'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hoje", required=True)
    ap.add_argument("--ontem", default=None)
    ap.add_argument("--data", required=True, help="YYYY-MM-DD")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    hoje_dt = date.fromisoformat(args.data)
    mes, dia = hoje_dt.month, hoje_dt.day
    mes_nome, mes_ab = MESES[mes - 1], MES_ABREV[mes - 1]

    with open(args.hoje, encoding="utf-8") as f:
        hoje = json.load(f)
    ontem = None
    if args.ontem and os.path.exists(args.ontem):
        with open(args.ontem, encoding="utf-8") as f:
            ontem = json.load(f)

    with open(os.path.join(REPO, "cache", "metas_2026.json"), encoding="utf-8") as f:
        metas = json.load(f)

    mkey = f"{mes:02d}"
    for h in ("VB", "VS"):
        if mkey not in metas[h]["metas"]:
            raise SystemExit(f"ERRO: metas_2026.json sem o mês {mkey} para {h}. Pare e avise Diogo.")

    tem_pickup = ontem is not None
    M = {}
    for sigla in ("VB", "VS"):
        src = hoje[sigla]
        rooms = src["room_count"]
        ef, prev = src["dias_efetivo"], src["dias_previsao"]
        agg = agrega(ef, rooms)
        meta = metas[sigla]["metas"][mkey]

        rec_real = src["subtotal_efetivo"]["rec_total"]
        otb = src["totalizacao"]["rec_total"]
        otb_rem = src["subtotal_previsao"]["rec_total"]
        n_prev = len(prev)

        y = yoy_window(sigla, mes, len(ef), rooms)

        # hoje vs ontem (dois últimos dias efetivos do relatório de HOJE)
        hv = None
        if len(ef) >= 2:
            a, b = ef[-1], ef[-2]
            dta, dtb = date.fromisoformat(a["data"]), date.fromisoformat(b["data"])
            hv = {
                "lab_hoje": f"{dta.day:02d}/{mes_ab}", "lab_ontem": f"{dtb.day:02d}/{mes_ab}",
                "occ_h": a["occ_pct"], "occ_o": b["occ_pct"], "d_occ": a["occ_pct"] - b["occ_pct"],
                "adr_h": a["adr"], "adr_o": b["adr"], "d_adr": a["adr"] - b["adr"],
                "rec_h": a["rec_total"], "rec_o": b["rec_total"], "d_rec": a["rec_total"] - b["rec_total"],
            }

        # pickup
        base = {}
        if tem_pickup:
            base = {d["data"]: d["rec_total"] for d in ontem[sigla]["dias_previsao"]}
        pick = []
        for d in prev:
            row = dict(d)
            if tem_pickup and d["data"] in base:
                row["delta"] = round(d["rec_total"] - base[d["data"]], 2)
            elif tem_pickup:
                row["delta"] = None
            pick.append(row)
        if tem_pickup and any(r.get("delta") is None for r in pick):
            # alguma data futura de hoje não existe em ontem -> não inventar
            pick = [r for r in pick if r.get("delta") is not None]

        jan_prev = (f"{date.fromisoformat(prev[0]['data']).day:02d}&ndash;"
                    f"{date.fromisoformat(prev[-1]['data']).day:02d}/{mes_ab}") if prev else "&mdash;"

        meta_batida = (rec_real >= meta["receita"]) or (otb >= meta["receita"])

        M[sigla] = {
            "rooms": rooms, "occ": agg["occ"], "adr": agg["adr"], "revpar": agg["revpar"],
            "janela": f"01&ndash;{dia:02d}/{mes_ab}",
            "janela_prev": jan_prev,
            "rec_real": rec_real, "otb": otb, "otb_rem": otb_rem, "n_prev": n_prev,
            "meta_rec": meta["receita"], "meta_adr": meta["adr"], "meta_occ": meta["occ"],
            "pct_meta_real": rec_real / meta["receita"] * 100,
            "pct_meta_otb": otb / meta["receita"] * 100,
            "ob_dia": (otb_rem / n_prev) if n_prev else 0.0,
            "nec_dia": ((meta["receita"] - rec_real) / n_prev) if n_prev else 0.0,
            "meta_batida": meta_batida,
            "yoy": y,
            "yoy_occ_pp": agg["occ"] - y["occ"],
            "yoy_adr_pct": ((agg["adr"] / y["adr"] - 1) * 100) if y["adr"] else 0.0,
            "yoy_revpar_pct": ((agg["revpar"] / y["revpar"] - 1) * 100) if y["revpar"] else 0.0,
            "hoje_vs_ontem": hv,
            "pickup": pick,
            "otb_occ": src["totalizacao"]["occ_pct"],
            "otb_adr": (src["totalizacao"]["rec_total"] / src["totalizacao"]["ocupadas"]
                        if src["totalizacao"]["ocupadas"] else 0.0),
            "n_ef": len(ef),
        }

    # ---- faixa combinada ----
    rec_comb = M["VB"]["rec_real"] + M["VS"]["rec_real"]
    otb_comb = M["VB"]["otb"] + M["VS"]["otb"]
    meta_comb = M["VB"]["meta_rec"] + M["VS"]["meta_rec"]
    pct_comb = otb_comb / meta_comb * 100
    gap_comb = otb_comb - meta_comb
    n_rest = M["VB"]["n_prev"]
    gap_cor = VERDE if gap_comb >= 0 else "#f87171"
    gap_lab = ("+ " if gap_comb >= 0 else "&ndash; ") + money(abs(gap_comb))
    pct_cor = VERDE if pct_comb >= 100 else "#fcd34d"

    # ---- alerta de deslocamento de dia de semana ----
    dow26 = date(hoje_dt.year, mes, 1).weekday()
    dow25 = date(hoje_dt.year - 1, mes, 1).weekday()
    alerta = ""
    if dow26 != dow25:
        shift = (dow26 - dow25) % 7
        shift = min(shift, 7 - shift)
        alerta = f'''<tr><td style="height:6px;font-size:1px;line-height:6px;">&nbsp;</td></tr>

<tr><td style="background-color:#fef3c7;border:1px solid #f59e0b;border-radius:4px;padding:8px 12px;font-size:10.5px;color:#92400e;">
<strong>&#9888; Atenção YoY:</strong> a janela 2026 (01&ndash;{dia:02d}/{mes_ab}) começa numa {DOW_LONGO[dow26]}; a janela 2025 equivalente começa numa {DOW_LONGO[dow25]} &mdash; período deslocado em {shift} dia{'s' if shift > 1 else ''} de semana. Leia a comparação YoY como direcional.
</td></tr>
'''

    # ---- nota de pickup ----
    if tem_pickup:
        d_ontem = date.fromisoformat(ontem["VB"]["dias_efetivo"][-1]["data"])
        label_analise = f"análise {d_ontem.day:02d}&rarr;{dia:02d}/{mes_ab}"
        nota_pickup = (f'Pickup calculado comparando a seção Previsão do relatório de hoje '
                       f'({dia:02d}/{mes_ab}) contra a de {d_ontem.day:02d}/{mes_ab}, para as mesmas datas futuras.')
    else:
        label_analise = "sem base anterior"
        nota_pickup = ('<strong>&Delta; Pickup omitido:</strong> o relatório do dia útil anterior não '
                       'está disponível na pasta &ldquo;Relatório Diário&rdquo;, portanto não há base de '
                       'comparação. Os valores de Occ/ADR/Receita abaixo são os de hoje.')

    # ---- tabela de atingimento ----
    def cel(v):
        c = VERDE if v >= 100 else (AMBAR if v >= 85 else VERMELHO)
        return c, pct(v)

    att = {}
    for s in ("VB", "VS"):
        m = M[s]
        meta_revpar = m["meta_adr"] * m["meta_occ"] / 100
        att[s] = [
            cel(m["otb_occ"] / m["meta_occ"] * 100),
            cel(m["otb_adr"] / m["meta_adr"] * 100),
            cel((m["otb"] / (m["rooms"] * (len(m["pickup"]) + m["n_ef"]))) / meta_revpar * 100
                if meta_revpar else 0),
            cel(m["pct_meta_otb"]),
        ]

    # ---- observações ----
    obs = []
    obs.append(f'&middot; <strong>Fonte:</strong> Occ/ADR/RevPAR/Receita vêm do relatório oficial FrontOffice '
               f'(Relatório VB/VS {dia:02d}-{mes:02d}.xls), parseados por <em>scripts/parse_daily.py</em> e '
               f'validados aritmeticamente (Subtotal Efetivo + Subtotal Previsão = TOTALIZAÇÃO confere nos dois hotéis).<br>')
    obs.append(f'&middot; <strong>Metas</strong> lidas de <em>cache/metas_2026.json</em> (Budget 2026 rev01) &mdash; '
               f'{mes_nome}: VB {money(M["VB"]["meta_rec"])} / ADR {money(M["VB"]["meta_adr"])} / Occ {pct(M["VB"]["meta_occ"])} '
               f'&middot; VS {money(M["VS"]["meta_rec"])} / ADR {money(M["VS"]["meta_adr"])} / Occ {pct(M["VS"]["meta_occ"])}.<br>')
    for s, nome in (("VB", "VB"), ("VS", "VS")):
        m = M[s]
        if m["meta_batida"]:
            obs.append(f'&middot; <strong>{nome}</strong> já superou a meta de receita do mês '
                       f'({pct(m["pct_meta_otb"])} do orçamento no OTB).<br>')
        else:
            obs.append(f'&middot; <strong>{nome}</strong> está a {pct(m["pct_meta_otb"])} da meta mensal (OTB), '
                       f'com {money(m["ob_dia"])}/dia já no books contra {money(m["nec_dia"])}/dia necessários nos '
                       f'{m["n_prev"]} dias restantes &mdash; pickup incremental de {money(m["nec_dia"] - m["ob_dia"])}/dia.<br>')
    if tem_pickup:
        for s in ("VB", "VS"):
            tot = sum(d["delta"] for d in M[s]["pickup"])
            neg = [date.fromisoformat(d["data"]).day for d in M[s]["pickup"] if d["delta"] < 0]
            txt = f'&middot; <strong>Pickup {s}:</strong> {sig_money(tot).replace("R$", "R$ ")} no agregado da janela futura'
            if neg:
                txt += f'; pickup negativo em {len(neg)} data(s): ' + ", ".join(f"{d:02d}/{mes_ab}" for d in neg)
            txt += '.<br>'
            obs.append(txt)
    else:
        obs.append(f'&middot; {nota_pickup}<br>')
    obs.append(f'&middot; <strong>YoY</strong> contra o relatório anual 2025 (base comparável: {M["VB"]["n_ef"]} dias, '
               f'01&ndash;{M["VB"]["n_ef"]:02d}/{mes_ab}): VB Occ {pct(M["VB"]["occ"])} vs {pct(M["VB"]["yoy"]["occ"])}, '
               f'ADR {money_dec(M["VB"]["adr"])} vs {money_dec(M["VB"]["yoy"]["adr"])} &middot; '
               f'VS Occ {pct(M["VS"]["occ"])} vs {pct(M["VS"]["yoy"]["occ"])}, '
               f'ADR {money_dec(M["VS"]["adr"])} vs {money_dec(M["VS"]["yoy"]["adr"])}.'
               + (' Ver nota de deslocamento de dia de semana acima.' if alerta else '') + '<br>')
    obs.append(f'&middot; <strong>Receita Realizada</strong> = Tot.Rec. do Subtotal Efetivo (dias já fechados, '
               f'inclui o dia corrente parcial); <strong>Total On the Books</strong> = TOTALIZAÇÃO do mês.')

    dias_mes = (date(hoje_dt.year, mes % 12 + 1, 1) - date(hoje_dt.year, mes, 1)).days if mes < 12 \
        else (date(hoje_dt.year + 1, 1, 1) - date(hoje_dt.year, 12, 1)).days

    html = f'''<table width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:820px;margin:0 auto;font-family:Arial,Helvetica,sans-serif;font-size:12px;color:#111827;">
<tr><td style="background-color:#111827;color:#ffffff;padding:12px 16px;border-radius:5px;">
<table width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
<td style="font-size:16px;font-weight:bold;color:#ffffff;">Dashboard Comercial &mdash; {mes_nome.capitalize()} {hoje_dt.year}</td>
<td align="right" style="font-size:11px;font-weight:bold;color:#fcd34d;background-color:#374151;padding:4px 10px;border-radius:10px;">{dia} de {mes_nome} de {hoje_dt.year} ({DOW_LONGO[hoje_dt.weekday()]})</td>
</tr></table>

<table width="100%" cellpadding="0" cellspacing="0" border="0"><tr><td style="font-size:10px;color:#9ca3af;padding-top:2px;">Receita Realizada &middot; On the Books &middot; Pace para Meta</td></tr></table>
</td></tr>

<tr><td style="height:8px;font-size:1px;line-height:8px;">&nbsp;</td></tr>

<tr><td style="background-color:#eff6ff;border:1px solid #93c5fd;border-radius:4px;padding:8px 12px;font-size:10.5px;color:#1e40af;">
<strong>&#9873; Nota de fonte:</strong> Occ/ADR/RevPAR/Receita extraídos diretamente de Relatório VB/VS {dia:02d}-{mes:02d}.xls (fonte oficial FrontOffice). Validação aritmética: Subtotal Efetivo + Subtotal Previsão = TOTALIZAÇÃO (confere nos dois hotéis). {nota_pickup} YoY da base anual 2025 ({M["VB"]["n_ef"]} dias comparáveis).
</td></tr>
{alerta}
<tr><td style="height:10px;font-size:1px;line-height:10px;">&nbsp;</td></tr>

<tr><td style="background-color:#1f2937;border-radius:5px;padding:10px 8px;">
<table width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
<td align="center" style="color:#ffffff;padding:4px;"><span style="font-size:15px;font-weight:800;color:#fcd34d;">{money(rec_comb)}</span><br><span style="font-size:8.5px;color:#9ca3af;text-transform:uppercase;">Receita Realiz. (VB+VS) 1&ndash;{dia}/{mes_ab}</span></td>
<td align="center" style="color:#ffffff;padding:4px;"><span style="font-size:15px;font-weight:800;color:#ffffff;">{money(otb_comb)}</span><br><span style="font-size:8.5px;color:#9ca3af;text-transform:uppercase;">Total On the Books (mês)</span></td>
<td align="center" style="color:#ffffff;padding:4px;"><span style="font-size:15px;font-weight:800;color:#ffffff;">{money(meta_comb)}</span><br><span style="font-size:8.5px;color:#9ca3af;text-transform:uppercase;">Meta Combinada</span></td>
<td align="center" style="color:#ffffff;padding:4px;"><span style="font-size:15px;font-weight:800;color:{pct_cor};">{pct(pct_comb)}</span><br><span style="font-size:8.5px;color:#9ca3af;text-transform:uppercase;">% da Meta (OB/Meta)</span></td>
<td align="center" style="color:#ffffff;padding:4px;"><span style="font-size:15px;font-weight:800;color:{gap_cor};">{gap_lab}</span><br><span style="font-size:8.5px;color:#9ca3af;text-transform:uppercase;">Gap para Meta</span></td>
<td align="center" style="color:#ffffff;padding:4px;"><span style="font-size:15px;font-weight:800;color:#ffffff;">{n_rest} dias</span><br><span style="font-size:8.5px;color:#9ca3af;text-transform:uppercase;">Restantes ({dia + 1}&ndash;{dias_mes}/{mes_ab})</span></td>
</tr></table>
</td></tr>

<tr><td style="height:12px;font-size:1px;line-height:12px;">&nbsp;</td></tr>

<!-- VB / VS KPI cards side by side -->
<tr><td>
<table width="100%" cellpadding="0" cellspacing="0" border="0"><tr valign="top">
<td width="50%" style="padding-right:6px;">
{card_hotel("VB", "Victory Business", "#1a56db", "#93c5fd", M["VB"])}
</td>

<td width="50%" style="padding-left:6px;">
{card_hotel("VS", "Victory Suites", "#7e3af2", "#c4b5fd", M["VS"])}
</td>
</tr></table>
</td></tr>

<tr><td style="height:12px;font-size:1px;line-height:12px;">&nbsp;</td></tr>

<!-- Meta attainment table -->
<tr><td>
<table width="100%" cellpadding="0" cellspacing="0" border="0" style="border:1px solid #e5e7eb;border-radius:5px;"><tr><td style="padding:10px;">
<span style="font-size:10.5px;font-weight:bold;text-transform:uppercase;color:#6b7280;">Atingimento de Meta &middot; {mes_nome.capitalize()} {hoje_dt.year} (mês inteiro, OTB)</span>
<table width="100%" cellpadding="6" cellspacing="0" border="0" style="margin-top:6px;border-collapse:collapse;">
<tr style="background-color:#f3f4f6;">
<td style="font-size:9px;font-weight:bold;color:#6b7280;text-transform:uppercase;border-bottom:1px solid #e5e7eb;">Hotel</td>
<td align="right" style="font-size:9px;font-weight:bold;color:#6b7280;text-transform:uppercase;border-bottom:1px solid #e5e7eb;">Occ%</td>
<td align="right" style="font-size:9px;font-weight:bold;color:#6b7280;text-transform:uppercase;border-bottom:1px solid #e5e7eb;">ADR</td>
<td align="right" style="font-size:9px;font-weight:bold;color:#6b7280;text-transform:uppercase;border-bottom:1px solid #e5e7eb;">RevPAR</td>
<td align="right" style="font-size:9px;font-weight:bold;color:#6b7280;text-transform:uppercase;border-bottom:1px solid #e5e7eb;">Receita</td>
</tr>
<tr>
<td style="font-weight:bold;color:#1a56db;border-bottom:1px solid #f3f4f6;">VB</td>
<td align="right" style="font-weight:bold;color:{att["VB"][0][0]};border-bottom:1px solid #f3f4f6;">{att["VB"][0][1]}</td>
<td align="right" style="font-weight:bold;color:{att["VB"][1][0]};border-bottom:1px solid #f3f4f6;">{att["VB"][1][1]}</td>
<td align="right" style="font-weight:bold;color:{att["VB"][2][0]};border-bottom:1px solid #f3f4f6;">{att["VB"][2][1]}</td>
<td align="right" style="font-weight:bold;color:{att["VB"][3][0]};border-bottom:1px solid #f3f4f6;">{att["VB"][3][1]}</td>
</tr>
<tr>
<td style="font-weight:bold;color:#7e3af2;">VS</td>
<td align="right" style="font-weight:bold;color:{att["VS"][0][0]};">{att["VS"][0][1]}</td>
<td align="right" style="font-weight:bold;color:{att["VS"][1][0]};">{att["VS"][1][1]}</td>
<td align="right" style="font-weight:bold;color:{att["VS"][2][0]};">{att["VS"][2][1]}</td>
<td align="right" style="font-weight:bold;color:{att["VS"][3][0]};">{att["VS"][3][1]}</td>
</tr>
</table>
</td></tr></table>
</td></tr>

<tr><td style="height:12px;font-size:1px;line-height:12px;">&nbsp;</td></tr>

<!-- Pickup tables side by side -->
<tr><td>
<table width="100%" cellpadding="0" cellspacing="0" border="0"><tr valign="top">
<td width="50%" style="padding-right:6px;">
{tabela_pickup("VB", M["VB"], mes_ab, tem_pickup, label_analise)}
</td>
<td width="50%" style="padding-left:6px;">
{tabela_pickup("VS", M["VS"], mes_ab, tem_pickup, label_analise)}
</td>
</tr></table>
</td></tr>

<tr><td style="height:12px;font-size:1px;line-height:12px;">&nbsp;</td></tr>

<tr><td style="font-size:9px;color:#6b7280;line-height:1.6;">
<strong style="color:#374151;">Observações:</strong><br>
{chr(10).join(obs)}
</td></tr>

<tr><td style="height:10px;font-size:1px;line-height:10px;">&nbsp;</td></tr>

<tr><td align="center" style="font-size:9px;color:#9ca3af;border-top:1px solid #e5e7eb;padding-top:8px;">
Relatório VB {dia:02d}-{mes:02d}.xls &middot; Relatório VS {dia:02d}-{mes:02d}.xls (fonte oficial) &nbsp;|&nbsp; Gerado em {dia:02d}/{mes:02d}/{hoje_dt.year} &nbsp;&middot;&nbsp; Período: {mes_nome} {hoje_dt.year} &nbsp;&middot;&nbsp; {n_rest} dias restantes
</td></tr>
</table>
'''

    with open(args.out, "w", encoding="utf-8") as f:
        f.write(html)

    # guarda-corpos: formato e-mail-safe
    low = html.lower()
    proibidos = [p for p in ("<style", "class=", "display:flex", "display:grid",
                             "<!doctype", "<head", "<body", "<html") if p in low]
    print("ARQUIVO:", args.out, f"({len(html)} bytes)")
    print("PROIBIDOS ENCONTRADOS:", proibidos if proibidos else "nenhum (OK)")
    print("PICKUP:", "incluído" if tem_pickup else "OMITIDO (sem relatório anterior)")
    for s in ("VB", "VS"):
        m = M[s]
        print(f"{s}: occ={m['occ']:.2f}% adr={m['adr']:.2f} revpar={m['revpar']:.2f} "
              f"| real={m['rec_real']:.0f} otb={m['otb']:.0f} meta={m['meta_rec']} "
              f"({m['pct_meta_otb']:.1f}%) | yoy occ {m['yoy']['occ']:.2f}% adr {m['yoy']['adr']:.2f} "
              f"| meta_batida={m['meta_batida']}")


if __name__ == "__main__":
    main()
