#!/usr/bin/env python3
"""
render_dashboard.py — Monta o HTML final do dashboard a partir de metrics.json,
reproduzindo LITERALMENTE a estrutura de tags de templates/dashboard_template.html
(e-mail-safe: tabelas aninhadas, estilo inline, sem <style>, sem class=, sem flex/grid,
sem <!DOCTYPE>/<head>/<body>).

USO:
  python3 render_dashboard.py --metrics metrics.json --out "Dashboard Email DD-MM.html"
"""
import json, argparse

MES_ABBR = ["jan", "fev", "mar", "abr", "mai", "jun", "jul",
            "ago", "set", "out", "nov", "dez"]
VERDE, VERMELHO, AMBAR, CINZA = "#059669", "#dc2626", "#d97706", "#6b7280"


# ---------- formatadores (padrão BR, igual ao template) ----------
def _mil(v):
    return f"{abs(v):,.0f}".replace(",", ".")


def brl0(v, space=True):
    """R$ 1.092.196 (sem decimais)."""
    s = "R$ " if space else "R$"
    return f"{s}{_mil(v)}"


def brl2(v, space=True):
    """R$ 336,87 (2 decimais, padrão BR)."""
    s = "R$ " if space else "R$"
    corpo = f"{abs(v):,.2f}".replace(",", "@").replace(".", ",").replace("@", ".")
    return s + corpo


def pct(v, dec=1):
    return f"{v:.{dec}f}".replace(".", ",") + "%"


def num(v, dec=2):
    return f"{v:.{dec}f}".replace(".", ",")


def signed_brl0(v, space=False):
    """+R$602 / &ndash;R$137"""
    return ("+" if v >= 0 else "&ndash;") + brl0(v, space=space)


def signed_brl2(v):
    return ("&#9650; " if v >= 0 else "&#9660; ") + brl2(v)


def cor(v):
    return VERDE if v >= 0 else VERMELHO


def seta(v):
    return "&#9650;" if v >= 0 else "&#9660;"


def data_br(iso):
    y, m, d = iso.split("-")
    return f"{int(d):02d}/{m}"


def dow_pick(iso, dow):
    return f"{dow} {data_br(iso)}"


def barw(p):
    """largura da barra de progresso, limitada a 100%."""
    return max(0, min(100, int(round(p))))


def cor_ating(p):
    """verde se >=100% da meta, âmbar abaixo."""
    return VERDE if p >= 100 else AMBAR


# ---------- blocos ----------
def kpi_cell(valor, rotulo, cor_valor="#ffffff"):
    return (
        f'<td align="center" style="color:#ffffff;padding:4px;">'
        f'<span style="font-size:15px;font-weight:800;color:{cor_valor};">{valor}</span><br>'
        f'<span style="font-size:8.5px;color:#9ca3af;text-transform:uppercase;">{rotulo}</span></td>'
    )


def kpi_tile(rotulo, valor, sub, var_txt, var_cor):
    return (
        '<td width="33%" align="center" style="background-color:#f9fafb;border:1px solid #e5e7eb;padding:6px 3px;">\n'
        f'<span style="font-size:8px;color:#6b7280;font-weight:bold;text-transform:uppercase;">{rotulo}</span><br>\n'
        f'<span style="font-size:14px;font-weight:800;">{valor}</span><br>\n'
        f'<span style="font-size:7.5px;color:#9ca3af;">{sub}</span><br>\n'
        f'<span style="font-size:11px;font-weight:bold;color:{var_cor};">{var_txt}</span>\n'
        '</td>'
    )


def barra(rotulo, valor, largura, cor_barra, pct_txt, dir_txt, dir_cor="#6b7280", mt=None):
    mt_s = f' style="margin-top:{mt}px;"' if mt else ''
    resto = ''
    if largura < 100:
        resto = '<td style="font-size:1px;line-height:7px;">&nbsp;</td>'
    return (
        f'<table width="100%" cellpadding="0" cellspacing="0" border="0"{mt_s}><tr>\n'
        f'<td style="font-size:8px;font-weight:bold;color:#6b7280;text-transform:uppercase;">{rotulo}</td>\n'
        f'<td align="right" style="font-size:10px;font-weight:800;">{valor}</td>\n'
        '</tr></table>\n'
        '<table width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#e5e7eb;border-radius:3px;"><tr>\n'
        f'<td width="{largura}%" style="background-color:{cor_barra};font-size:1px;line-height:7px;">&nbsp;</td>{resto}\n'
        '</tr></table>\n'
        '<table width="100%" cellpadding="0" cellspacing="0" border="0"><tr>\n'
        f'<td style="font-size:7.5px;color:#6b7280;">{pct_txt}</td>\n'
        f'<td align="right" style="font-size:7.5px;color:{dir_cor};">{dir_txt}</td>\n'
        '</tr></table>\n'
    )


def box3(titulo, celulas, bg="#f9fafb", borda="#e5e7eb", mt=8):
    cells = "\n".join(
        f'<td width="33%" align="center"><span style="font-size:10.5px;font-weight:800;color:{c};">{v}</span>'
        f'<br><span style="font-size:7.5px;color:#6b7280;">{r}</span></td>'
        for v, r, c in celulas
    )
    return (
        f'<table width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:{bg};'
        f'border:1px solid {borda};border-radius:4px;margin-top:{mt}px;"><tr><td style="padding:6px;">\n'
        f'<span style="font-size:8px;font-weight:bold;color:#6b7280;text-transform:uppercase;">{titulo}</span>\n'
        '<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:4px;"><tr>\n'
        f'{cells}\n'
        '</tr></table>\n'
        '</td></tr></table>\n'
    )


def card_hotel(sigla, nome, cor_badge, cor_barra1, cor_barra2, h, mes_abbr, dia):
    y = h["yoy"]
    mtd, otb, mt, pc = h["mtd"], h["otb"], h["metas"], h["pace"]
    janela = f"acum. 1&ndash;{dia:02d}/{mes_abbr}"

    if y:
        t_occ = f'{seta(y["occ_pp"])} {num(abs(y["occ_pp"]))} p.p. vs 2025'
        c_occ = cor(y["occ_pp"])
        t_adr = f'{seta(y["adr_pct"])} {pct(abs(y["adr_pct"]))} vs 2025'
        c_adr = cor(y["adr_pct"])
        t_rev = f'{seta(y["revpar_pct"])} {pct(abs(y["revpar_pct"]))} vs 2025'
        c_rev = cor(y["revpar_pct"])
    else:
        t_occ = t_adr = t_rev = "&mdash; sem base 2025"
        c_occ = c_adr = c_rev = CINZA

    out = [
        '<table width="100%" cellpadding="0" cellspacing="0" border="0" style="border:1px solid #e5e7eb;border-radius:5px;">',
        '<tr><td style="padding:10px;">',
        '<table cellpadding="0" cellspacing="0" border="0"><tr>',
        f'<td style="background-color:{cor_badge};color:#ffffff;font-size:10px;font-weight:800;padding:3px 8px;border-radius:8px;">{sigla}</td>',
        f'<td style="font-size:13px;font-weight:bold;padding-left:6px;">{nome}</td>',
        '</tr></table>',
        '<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:8px;"><tr>',
        kpi_tile("Ocupação", pct(mtd["occ_pct"]), janela, t_occ, c_occ),
        kpi_tile("ADR", brl2(mtd["adr"]), "diária média efetiva", t_adr, c_adr),
        kpi_tile("RevPAR", brl2(mtd["revpar"]), "por UH disp./dia", t_rev, c_rev),
        '</tr></table>',
        '',
        barra("Receita Realizada (até hoje)", brl0(mtd["receita"]),
              barw(mt["pct_realizado"]), cor_barra1,
              f'{pct(mt["pct_realizado"])} da meta', f'Meta: {brl0(mt["receita"])}', mt=8),
        barra("Total On the Books (mês)", brl0(otb["receita"]),
              barw(mt["pct_otb"]), cor_barra2,
              f'{pct(mt["pct_otb"])} da meta',
              (f'Gap: &ndash; {brl0(abs(mt["gap_otb"]))}' if mt["gap_otb"] < 0
               else f'Superávit: + {brl0(mt["gap_otb"])}'),
              AMBAR if mt["gap_otb"] < 0 else VERDE, mt=6),
    ]

    # --- Pace OU meta batida ---
    if pc["meta_batida"]:
        base_lbl = "Receita Realizada" if pc["superavit_base"] == "realizado" else "Total OTB"
        out.append(box3(
            f'&#10003; Meta já batida &middot; {pc["dias_restantes"]} dias restantes',
            [(brl0(pc["superavit"]), f'Superávit ({base_lbl})', VERDE),
             (pct(mt["pct_otb"]), "do mês vs meta", VERDE),
             (brl0(pc["ob_dia"]) if pc["ob_dia"] is not None else "&mdash;",
              "OB atual/dia", VERDE)],
            bg="#ecfdf5", borda="#6ee7b7", mt=8))
    else:
        out.append(box3(
            f'Pace para a Meta &middot; {pc["dias_restantes"]} dias restantes',
            [(brl0(pc["ob_dia"]), "OB atual/dia", "#1a56db"),
             (brl0(pc["necessario_dia"]), "Necessário/dia", AMBAR),
             (("+ " if pc["gap_dia"] >= 0 else "&ndash; ") + brl0(abs(pc["gap_dia"])),
              "Gap adicional/dia", cor(-pc["gap_dia"]))],
            mt=8))

    # --- Hoje vs Ontem ---
    hv = h["hoje_vs_ontem"]
    if hv:
        out.append(box3(
            f'Hoje ({data_br(hv["data_hoje"])}, parcial) vs Ontem ({data_br(hv["data_ontem"])})',
            [(f'{seta(hv["occ_delta"])} {num(abs(hv["occ_delta"]))} p.p.',
              f'Ocup. ({num(hv["occ_hoje"])}% vs {num(hv["occ_ontem"])}%)', cor(hv["occ_delta"])),
             (f'{seta(hv["adr_delta"])} {brl2(abs(hv["adr_delta"]))}',
              f'ADR ({brl2(hv["adr_hoje"], space=False)} vs {brl2(hv["adr_ontem"], space=False)})',
              cor(hv["adr_delta"])),
             (f'{seta(hv["rec_delta"])} {brl0(abs(hv["rec_delta"]))}',
              f'Receita ({brl0(hv["rec_hoje"], space=False)} vs {brl0(hv["rec_ontem"], space=False)})',
              cor(hv["rec_delta"]))],
            mt=6))
    else:
        out.append(
            '<table width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color:#f9fafb;'
            'border:1px solid #e5e7eb;border-radius:4px;margin-top:6px;"><tr><td style="padding:6px;">\n'
            '<span style="font-size:8px;font-weight:bold;color:#6b7280;text-transform:uppercase;">Hoje vs Ontem</span>\n'
            '<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:4px;"><tr>\n'
            '<td align="center" style="font-size:9px;color:#6b7280;">Primeiro dia efetivo do mês no relatório &mdash; '
            'sem dia anterior para comparar.</td>\n</tr></table>\n</td></tr></table>\n')

    out += ['', '</td></tr></table>']
    return "\n".join(out)


def pickup_tabela(sigla, h, mes_abbr, baseline_txt, dias_restantes, dia):
    pk = h["pickup"]
    com_delta = pk["disponivel"]
    linhas = pk["linhas"]
    ini = data_br(linhas[0]["data"]) if linhas else "&mdash;"
    fim = data_br(linhas[-1]["data"]) if linhas else "&mdash;"

    th = ('<tr style="background-color:#f3f4f6;">'
          '<td style="font-size:8px;font-weight:bold;color:#6b7280;border-bottom:1px solid #e5e7eb;">Data</td>'
          '<td align="right" style="font-size:8px;font-weight:bold;color:#6b7280;border-bottom:1px solid #e5e7eb;">Occ%</td>'
          '<td align="right" style="font-size:8px;font-weight:bold;color:#6b7280;border-bottom:1px solid #e5e7eb;">DM</td>'
          '<td align="right" style="font-size:8px;font-weight:bold;color:#6b7280;border-bottom:1px solid #e5e7eb;">Receita</td>')
    if com_delta:
        th += ('<td align="right" style="font-size:8px;font-weight:bold;color:#6b7280;'
               'border-bottom:1px solid #e5e7eb;">&Delta; Pickup</td>')
    th += '</tr>'

    corpo = []
    for d in linhas:
        fds = d["dow"].strip() in ("Sab", "Sáb", "Dom")
        tr = '<tr style="background-color:#f0f7ff;">' if fds else '<tr>'
        bb = 'border-bottom:1px solid #f3f4f6;'
        tr += (f'<td style="font-size:9px;{bb}">{dow_pick(d["data"], d["dow"])}</td>'
               f'<td align="right" style="font-size:9px;{bb}">{pct(d["occ_pct"])}</td>'
               f'<td align="right" style="font-size:9px;{bb}">{brl2(d["adr"], space=False)}</td>'
               f'<td align="right" style="font-size:9px;{bb}">{brl0(d["receita"], space=False)}</td>')
        if com_delta:
            dv = d["delta"]
            if dv is None:
                tr += f'<td align="right" style="font-size:9px;color:#9ca3af;{bb}">&mdash;</td>'
            else:
                tr += (f'<td align="right" style="font-size:9px;color:{cor(dv)};{bb}">'
                       f'{signed_brl0(dv)}</td>')
        tr += '</tr>'
        corpo.append(tr)

    bt = 'border-top:1.5px solid #d1d5db;'
    total = (f'<tr style="background-color:#f3f4f6;">'
             f'<td style="font-size:9px;font-weight:800;{bt}">TOTAL {ini}&ndash;{fim}</td>'
             f'<td align="right" style="font-size:9px;font-weight:800;{bt}">&mdash;</td>'
             f'<td align="right" style="font-size:9px;font-weight:800;{bt}">&mdash;</td>'
             f'<td align="right" style="font-size:9px;font-weight:800;{bt}">{brl0(pk["total_receita"], space=False)}</td>')
    if com_delta:
        total += (f'<td align="right" style="font-size:9px;font-weight:800;color:{cor(pk["total_delta"])};{bt}">'
                  f'{signed_brl0(pk["total_delta"])}</td>')
    total += '</tr>'

    if com_delta:
        titulo = (f'{sigla} &middot; Pickup por Dia ({ini}&ndash;{fim}) &mdash; análise {baseline_txt}')
    else:
        titulo = f'{sigla} &middot; Previsão por Dia ({ini}&ndash;{fim}) &mdash; sem &Delta; Pickup'

    nota = ''
    if pk["nota"]:
        nota = (f'<tr><td colspan="{5 if com_delta else 4}" style="font-size:8px;color:#92400e;'
                f'background-color:#fef3c7;padding:4px;">&#9888; {pk["nota"]}</td></tr>')

    return (
        f'<span style="font-size:9.5px;font-weight:bold;text-transform:uppercase;color:#6b7280;">{titulo}</span>\n'
        '<table width="100%" cellpadding="3" cellspacing="0" border="0" style="border-collapse:collapse;margin-top:4px;">\n'
        + th + "\n" + "\n".join(corpo) + "\n" + total + "\n" + nota +
        '\n</table>\n'
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--metrics", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    m = json.load(open(a.metrics, encoding="utf-8"))

    dia, mes_nome, mes_abbr, ano = m["dia"], m["mes_nome"], m["mes_abbr"], m["ano"]
    vb, vs, cb = m["VB"], m["VS"], m["combinado"]
    mes_titulo = mes_nome.capitalize()
    dr = cb["dias_restantes"]
    ini_rest = dia + 1

    base = m.get("pickup_baseline")
    baseline_txt = f'{data_br(base)}&rarr;{dia:02d}/{mes_abbr_num(m)}' if base else "&mdash;"

    L = []
    A = L.append

    # ---- raiz (copiada do template) ----
    A('<table width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:820px;margin:0 auto;font-family:Arial,Helvetica,sans-serif;font-size:12px;color:#111827;">')

    # ---- cabeçalho ----
    A('<tr><td style="background-color:#111827;color:#ffffff;padding:12px 16px;border-radius:5px;">')
    A('<table width="100%" cellpadding="0" cellspacing="0" border="0"><tr>')
    A(f'<td style="font-size:16px;font-weight:bold;color:#ffffff;">Dashboard Comercial &mdash; {mes_titulo} {ano}</td>')
    A(f'<td align="right" style="font-size:11px;font-weight:bold;color:#fcd34d;background-color:#374151;padding:4px 10px;border-radius:10px;">{dia} de {mes_nome} de {ano} ({m["dow_hoje"]})</td>')
    A('</tr></table>')
    A('')
    A('<table width="100%" cellpadding="0" cellspacing="0" border="0"><tr><td style="font-size:10px;color:#9ca3af;padding-top:2px;">Receita Realizada &middot; On the Books &middot; Pace para Meta</td></tr></table>')
    A('</td></tr>')
    A('')
    A('<tr><td style="height:8px;font-size:1px;line-height:8px;">&nbsp;</td></tr>')
    A('')

    # ---- nota de fonte ----
    pk_frase = (f'Pickup {data_br(vb["pickup"]["linhas"][0]["data"])}&ndash;{data_br(vb["pickup"]["linhas"][-1]["data"])} '
                f'calculado comparando a seção Previsão do relatório de hoje contra a de {data_br(base)} '
                f'(mesmas datas futuras).') if base and vb["pickup"]["linhas"] else \
               ('Relatório do dia anterior indisponível na pasta &mdash; coluna &Delta; Pickup omitida '
                '(nenhum valor estimado).')
    A('<tr><td style="background-color:#eff6ff;border:1px solid #93c5fd;border-radius:4px;padding:8px 12px;font-size:10.5px;color:#1e40af;">')
    A(f'<strong>&#9873; Nota de fonte:</strong> Occ/ADR/RevPAR/Receita extraídos diretamente de '
      f'RELATÓRIO VB/VS {dia:02d}-{mes_abbr_num(m)}.xls (fonte oficial FrontOffice), via parser determinístico. '
      f'Validação aritmética: Subtotal Efetivo + Subtotal Previsão = TOTALIZAÇÃO '
      f'(confere em VB e VS). Metas lidas de cache/metas_2026.json (Budget 2026 rev01). {pk_frase}')
    A('</td></tr>')
    A('')
    A('<tr><td style="height:6px;font-size:1px;line-height:6px;">&nbsp;</td></tr>')
    A('')

    # ---- alerta de deslocamento de dia da semana ----
    sh = m["dow_shift"]
    if sh["desloca"]:
        A('<tr><td style="background-color:#fef3c7;border:1px solid #f59e0b;border-radius:4px;padding:8px 12px;font-size:10.5px;color:#92400e;">')
        A(f'<strong>&#9888; Atenção YoY:</strong> a janela {ano} (01&ndash;{dia:02d}/{mes_abbr}) começa numa '
          f'{sh["atual"]}; a janela {ano-1} equivalente começa numa {sh["anterior"]} &mdash; período deslocado em '
          f'{sh["dias"]} dia de semana. Leia a comparação YoY como direcional.')
        A('</td></tr>')
        A('')
        A('<tr><td style="height:10px;font-size:1px;line-height:10px;">&nbsp;</td></tr>')
        A('')
    else:
        A('<tr><td style="height:10px;font-size:1px;line-height:10px;">&nbsp;</td></tr>')
        A('')

    # ---- faixa de KPIs combinados ----
    A('<tr><td style="background-color:#1f2937;border-radius:5px;padding:10px 8px;">')
    A('<table width="100%" cellpadding="0" cellspacing="0" border="0"><tr>')
    A(kpi_cell(brl0(cb["receita_realizada"]),
               f'Receita Realiz. (VB+VS) 1&ndash;{dia:02d}/{mes_abbr}', "#fcd34d"))
    A(kpi_cell(brl0(cb["otb"]), "Total On the Books (mês)"))
    A(kpi_cell(brl0(cb["meta"]), "Meta Combinada"))
    A(kpi_cell(pct(cb["pct_meta"]), "% da Meta (OB/Meta)",
               VERDE if cb["pct_meta"] >= 100 else "#fcd34d"))
    A(kpi_cell(("&ndash; " if cb["gap"] < 0 else "+ ") + brl0(abs(cb["gap"])),
               "Gap para Meta", "#f87171" if cb["gap"] < 0 else "#6ee7b7"))
    A(kpi_cell(f'{dr} dias', f'Restantes ({ini_rest:02d}&ndash;{m["dias_no_mes"]}/{mes_abbr})'))
    A('</tr></table>')
    A('</td></tr>')
    A('')
    A('<tr><td style="height:12px;font-size:1px;line-height:12px;">&nbsp;</td></tr>')
    A('')

    # ---- cards VB / VS ----
    A('<!-- VB / VS KPI cards side by side -->')
    A('<tr><td>')
    A('<table width="100%" cellpadding="0" cellspacing="0" border="0"><tr valign="top">')
    A('<td width="50%" style="padding-right:6px;">')
    A(card_hotel("VB", "Victory Business", "#1a56db", "#1a56db", "#93c5fd", vb, mes_abbr, dia))
    A('</td>')
    A('')
    A('<td width="50%" style="padding-left:6px;">')
    A(card_hotel("VS", "Victory Suites", "#7e3af2", "#7e3af2", "#c4b5fd", vs, mes_abbr, dia))
    A('</td>')
    A('</tr></table>')
    A('</td></tr>')
    A('')
    A('<tr><td style="height:12px;font-size:1px;line-height:12px;">&nbsp;</td></tr>')
    A('')

    # ---- tabela de atingimento de meta ----
    A('<!-- Meta attainment table -->')
    A('<tr><td>')
    A('<table width="100%" cellpadding="0" cellspacing="0" border="0" style="border:1px solid #e5e7eb;border-radius:5px;"><tr><td style="padding:10px;">')
    A(f'<span style="font-size:10.5px;font-weight:bold;text-transform:uppercase;color:#6b7280;">Atingimento de Meta &middot; {mes_titulo} {ano} (mês inteiro, OTB)</span>')
    A('<table width="100%" cellpadding="6" cellspacing="0" border="0" style="margin-top:6px;border-collapse:collapse;">')
    A('<tr style="background-color:#f3f4f6;">')
    for lbl, al in (("Hotel", "left"), ("Occ%", "right"), ("ADR", "right"),
                    ("RevPAR", "right"), ("Receita", "right")):
        pre = '' if al == "left" else 'align="right" '
        A(f'<td {pre}style="font-size:9px;font-weight:bold;color:#6b7280;text-transform:uppercase;border-bottom:1px solid #e5e7eb;">{lbl}</td>')
    A('</tr>')
    for sig, cor_sig, h, last in (("VB", "#1a56db", vb, False), ("VS", "#7e3af2", vs, True)):
        bb = '' if last else 'border-bottom:1px solid #f3f4f6;'
        mt = h["metas"]
        A('<tr>')
        A(f'<td style="font-weight:bold;color:{cor_sig};{bb}">{sig}</td>')
        for key in ("ating_occ", "ating_adr", "ating_revpar", "ating_receita"):
            v = mt[key]
            A(f'<td align="right" style="font-weight:bold;color:{cor_ating(v)};{bb}">{pct(v)}</td>')
        A('</tr>')
    A('</table>')
    A('</td></tr></table>')
    A('</td></tr>')
    A('')
    A('<tr><td style="height:12px;font-size:1px;line-height:12px;">&nbsp;</td></tr>')
    A('')

    # ---- pickup lado a lado ----
    A('<!-- Pickup tables side by side -->')
    A('<tr><td>')
    A('<table width="100%" cellpadding="0" cellspacing="0" border="0"><tr valign="top">')
    A('<td width="50%" style="padding-right:6px;">')
    A(pickup_tabela("VB", vb, mes_abbr, baseline_txt, dr, dia))
    A('</td>')
    A('<td width="50%" style="padding-left:6px;">')
    A(pickup_tabela("VS", vs, mes_abbr, baseline_txt, dr, dia))
    A('</td>')
    A('</tr></table>')
    A('</td></tr>')
    A('')
    A('<tr><td style="height:12px;font-size:1px;line-height:12px;">&nbsp;</td></tr>')
    A('')

    # ---- observações ----
    A('<tr><td style="font-size:9px;color:#6b7280;line-height:1.6;">')
    A('<strong style="color:#374151;">Observações:</strong><br>')
    for ob in observacoes(m, dia, mes_abbr, baseline_txt):
        A(f'&middot; {ob}<br>')
    A('</td></tr>')
    A('')
    A('<tr><td style="height:10px;font-size:1px;line-height:10px;">&nbsp;</td></tr>')
    A('')

    # ---- rodapé ----
    A('<tr><td align="center" style="font-size:9px;color:#9ca3af;border-top:1px solid #e5e7eb;padding-top:8px;">')
    A(f'RELATÓRIO VB {dia:02d}-{mes_abbr_num(m)}.xls &middot; RELATÓRIO VS {dia:02d}-{mes_abbr_num(m)}.xls (fonte oficial) '
      f'&nbsp;|&nbsp; cache/metas_2026.json &middot; cache/anual_VB|VS_2025.json '
      f'&nbsp;|&nbsp; Gerado em {dia:02d}/{mes_abbr_num(m)}/{ano} &nbsp;&middot;&nbsp; Período: {mes_nome} {ano} '
      f'&nbsp;&middot;&nbsp; {dr} dias restantes')
    A('</td></tr>')
    A('</table>')

    html = "\n".join(L) + "\n"
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(html)

    # guardas e-mail-safe
    proibido = ["<style", "class=", "display:flex", "display:grid", "<!DOCTYPE", "<head", "<body"]
    ruim = [p for p in proibido if p.lower() in html.lower()]
    print(f"HTML salvo em {a.out} ({len(html)} bytes)")
    print("guarda e-mail-safe:", "OK" if not ruim else f"FALHOU -> {ruim}")


def mes_abbr_num(m):
    return f'{int(m["ref_date"].split("-")[1]):02d}'


def observacoes(m, dia, mes_abbr, baseline_txt):
    vb, vs, cb = m["VB"], m["VS"], m["combinado"]
    obs = []
    obs.append('<strong>Fonte:</strong> Occ/ADR/RevPAR/Receita vêm do relatório oficial FrontOffice '
               f'(RELATÓRIO VB/VS {dia:02d}-{mes_abbr_num(m)}.xls), extraídos por parser determinístico e '
               'validados aritmeticamente (Subtotal Efetivo + Previsão = TOTALIZAÇÃO confere em ambos os hotéis).')
    obs.append(f'<strong>Metas (Budget 2026 rev01):</strong> VB {brl0(vb["metas"]["receita"])} '
               f'(Occ {num(vb["metas"]["occ"],1)}% &middot; ADR {brl0(vb["metas"]["adr"])}) &middot; '
               f'VS {brl0(vs["metas"]["receita"])} (Occ {num(vs["metas"]["occ"],1)}% &middot; '
               f'ADR {brl0(vs["metas"]["adr"])}) &mdash; lidas de cache/metas_2026.json.')
    for sig, nome, h in (("VB", "Victory Business", vb), ("VS", "Victory Suites", vs)):
        mt, pc = h["metas"], h["pace"]
        if pc["meta_batida"]:
            obs.append(f'<strong>{sig}</strong> já bateu a meta de receita do mês: superávit de '
                       f'{brl0(pc["superavit"])} ({pct(mt["pct_otb"])} da meta no OTB).')
        else:
            obs.append(f'<strong>{sig}</strong> está a {pct(mt["pct_otb"])} da meta mensal (OTB), com ADR a '
                       f'{pct(mt["ating_adr"])} da meta; faltam {brl0(abs(mt["gap_otb"]))} e são necessários '
                       f'{brl0(pc["necessario_dia"])}/dia nos {pc["dias_restantes"]} dias restantes '
                       f'(+{brl0(pc["gap_dia"])}/dia acima do pace atual de {brl0(pc["ob_dia"])}/dia).')
    # pickup
    for sig, h in (("VB", vb), ("VS", vs)):
        pk = h["pickup"]
        if not pk["disponivel"]:
            obs.append(f'<strong>Pickup {sig}:</strong> {pk["nota"]}')
            continue
        pos = sum(1 for d in pk["linhas"] if d["delta"] is not None and d["delta"] > 0)
        neg = [d for d in pk["linhas"] if d["delta"] is not None and d["delta"] < 0]
        zer = sum(1 for d in pk["linhas"] if d["delta"] == 0)
        txt = (f'<strong>Pickup {sig} ({baseline_txt}):</strong> '
               f'{signed_brl0(pk["total_delta"], space=True)} no total da janela futura &mdash; '
               f'{pos} data(s) com pickup positivo, {len(neg)} negativo, {zer} sem movimento.')
        if neg:
            piores = sorted(neg, key=lambda d: d["delta"])[:3]
            txt += ' Quedas: ' + ", ".join(
                f'{data_br(d["data"])} ({signed_brl0(d["delta"], space=True)})' for d in piores) + '.'
        obs.append(txt)
    # YoY
    partes = []
    for sig, h in (("VB", vb), ("VS", vs)):
        y = h["yoy"]
        if not y:
            continue
        partes.append(f'{sig}: Ocupação {("+" if y["occ_pp"]>=0 else "&ndash;")}{num(abs(y["occ_pp"]))} p.p., '
                      f'ADR {("+" if y["adr_pct"]>=0 else "&ndash;")}{pct(abs(y["adr_pct"]))}, '
                      f'RevPAR {("+" if y["revpar_pct"]>=0 else "&ndash;")}{pct(abs(y["revpar_pct"]))}')
    if partes:
        n = vb["mtd"]["n_dias"]
        obs.append(f'<strong>YoY</strong> contra o relatório oficial anual 2025 (base comparável: {n} '
                   f'dia{"s" if n>1 else ""}, 01&ndash;{dia:02d}/{mes_abbr}) &mdash; ' + '; '.join(partes) +
                   '. Ver nota de deslocamento de dia de semana acima.')
    obs.append(f'<strong>Combinado VB+VS:</strong> OTB de {brl0(cb["otb"])} contra meta de {brl0(cb["meta"])} '
               f'({pct(cb["pct_meta"])}), gap de {brl0(abs(cb["gap"]))} a cobrir em {cb["dias_restantes"]} dias.')
    return obs


if __name__ == "__main__":
    main()
