#!/usr/bin/env python3
"""Rebuild BOTH Word documents updated with the new full 3-D transient
OpenFOAM 14 simulation data from `Openfoam sim results/` and updated `figures/`.

Outputs (preserving the user's exact filenames):
  1. documents/Rocket Landing Research_Paper.docx
  2. documents/Rocket_Landing_Explained_For_8th_Graders.docx
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd
from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(r"C:\Users\susha\OneDrive\Desktop\rocket_cfd_study")
DATA = ROOT / "data"
FIGS = ROOT / "figures"
ASSETS = ROOT / "documents" / "assets"
PAPER_OUT = ROOT / "documents" / "Rocket Landing Research_Paper.docx"
KID_OUT = ROOT / "documents" / "Rocket_Landing_Explained_For_8th_Graders.docx"

# Shared XML utilities
def shd(cell, fill_hex: str) -> None:
    cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))

def mar(cell, top=60, bottom=60, left=80, right=80) -> None:
    tcMar = OxmlElement("w:tcMar")
    for s, v in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        n = OxmlElement(f"w:{s}"); n.set(qn("w:w"), str(v)); n.set(qn("w:type"), "dxa"); tcMar.append(n)
    cell._tc.get_or_add_tcPr().append(tcMar)

def bdr(cell, top=None, bottom=None, left=None, right=None) -> None:
    tcB = OxmlElement("w:tcBorders")
    for edge, spec in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        if spec is None:
            continue
        el = OxmlElement(f"w:{edge}")
        if spec[0] == "none":
            el.set(qn("w:val"), "none")
        else:
            el.set(qn("w:val"), "single"); el.set(qn("w:sz"), str(spec[0]))
            el.set(qn("w:space"), "0"); el.set(qn("w:color"), spec[1])
        tcB.append(el)
    cell._tc.get_or_add_tcPr().append(tcB)

def no_tbl_bdr(t) -> None:
    t._tbl.tblPr.append(parse_xml(
        f'<w:tblBorders {nsdecls("w")}><w:top w:val="none"/><w:left w:val="none"/>'
        '<w:bottom w:val="none"/><w:right w:val="none"/><w:insideH w:val="none"/><w:insideV w:val="none"/></w:tblBorders>'
    ))

def col_w(t, ws: Sequence[float]) -> None:
    t.autofit = False
    t._tbl.tblPr.append(parse_xml(f'<w:tblLayout {nsdecls("w")} w:type="fixed"/>'))
    t._tbl.tblPr.append(parse_xml(f'<w:tblW {nsdecls("w")} w:w="{int(round(sum(ws)*1440))}" w:type="dxa"/>'))
    tg = t._tbl.tblGrid
    if tg is not None:
        for ch in list(tg): tg.remove(ch)
        for w in ws:
            g = OxmlElement("w:gridCol"); g.set(qn("w:w"), str(int(round(w * 1440)))); tg.append(g)
    for row in t.rows:
        for cell, w in zip(row.cells, ws):
            tp = cell._tc.get_or_add_tcPr()
            for old in tp.findall(qn("w:tcW")): tp.remove(old)
            tcW = OxmlElement("w:tcW"); tcW.set(qn("w:w"), str(int(round(w * 1440)))); tcW.set(qn("w:type"), "dxa"); tp.append(tcW)

def cant_split(row) -> None:
    row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))

def tbl_hdr(row) -> None:
    row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))

def p_bot_bdr(p, sz=6, color="475569", space=5) -> None:
    p._p.get_or_add_pPr().append(parse_xml(
        f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="{sz}" w:space="{space}" w:color="{color}"/></w:pBdr>'
    ))

def add_page_num(run) -> None:
    run._r.append(parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls("w")))
    run._r.append(parse_xml(r'<w:instrText %s xml:space="preserve"> PAGE </w:instrText>' % nsdecls("w")))
    run._r.append(parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w")))
    run._r.append(parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w")))


# ==============================================================================
# DOCUMENT 1: JOURNAL-FORMATTED RESEARCH PAPER (v2.1 — Steady + 3-D Transient)
# ==============================================================================
def build_paper(df_mesh, df_aero, df_re, df_sum, df_pair, df_ws, df_uc, gci, geom, cval, tsum) -> None:
    CHARCOAL = RGBColor(0x14, 0x18, 0x1F)
    NAVY = RGBColor(0x1B, 0x49, 0x65)
    MUTED = RGBColor(0x47, 0x55, 0x69)
    RULE_HEX, NAVY_HEX, LIGHT_BG, CALLOUT_BG, ALT_ROW = "1A1A1A", "1B4965", "F1F5F9", "F4F7FA", "F8FAFC"

    def bp(doc, text, sa=5.2, sb=0.0, align=WD_ALIGN_PARAGRAPH.JUSTIFY, size=10.1, bold=False, italic=False, color=CHARCOAL, kwn=False):
        p = doc.add_paragraph(); p.alignment = align
        pf = p.paragraph_format; pf.space_before = Pt(sb); pf.space_after = Pt(sa); pf.line_spacing = 1.15; pf.keep_with_next = kwn
        r = p.add_run(text); r.font.name = "Times New Roman"; r.font.size = Pt(size); r.font.bold = bold; r.font.italic = italic; r.font.color.rgb = color
        return p

    def bul(doc, lead, text, size=9.9):
        p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pf = p.paragraph_format; pf.left_indent = Inches(0.27); pf.first_line_indent = Inches(-0.14)
        pf.space_before = Pt(0.5); pf.space_after = Pt(2.8); pf.line_spacing = 1.13
        rb = p.add_run("•  "); rb.font.name = "Times New Roman"; rb.font.size = Pt(size); rb.font.bold = True; rb.font.color.rgb = NAVY
        if lead:
            rl = p.add_run(lead + " "); rl.font.name = "Times New Roman"; rl.font.size = Pt(size); rl.font.bold = True; rl.font.color.rgb = CHARCOAL
        rt = p.add_run(text); rt.font.name = "Times New Roman"; rt.font.size = Pt(size); rt.font.color.rgb = CHARCOAL

    def h1(doc, title, sb=12.0):
        p = doc.add_paragraph(); pf = p.paragraph_format; pf.space_before = Pt(sb); pf.space_after = Pt(4.0); pf.keep_with_next = True
        r = p.add_run(title); r.font.name = "Times New Roman"; r.font.size = Pt(12.0); r.font.bold = True; r.font.color.rgb = CHARCOAL

    def h2(doc, title, sb=8.5):
        p = doc.add_paragraph(); pf = p.paragraph_format; pf.space_before = Pt(sb); pf.space_after = Pt(2.8); pf.keep_with_next = True
        r = p.add_run(title); r.font.name = "Times New Roman"; r.font.size = Pt(10.6); r.font.bold = True; r.font.color.rgb = NAVY

    def callout(doc, heading, body):
        t = doc.add_table(rows=1, cols=1); t.alignment = WD_TABLE_ALIGNMENT.CENTER; no_tbl_bdr(t)
        c = t.cell(0, 0); col_w(t, [6.94]); shd(c, CALLOUT_BG); mar(c, 85, 85, 140, 115)
        bdr(c, left=(22, NAVY_HEX), top=(4, "D8E2EC"), bottom=(4, "D8E2EC"), right=(4, "D8E2EC")); cant_split(t.rows[0])
        p = c.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY; p.paragraph_format.space_after = Pt(0); p.paragraph_format.line_spacing = 1.14
        rh = p.add_run(heading + "  "); rh.font.name = "Times New Roman"; rh.font.size = Pt(9.6); rh.font.bold = True; rh.font.color.rgb = NAVY
        rb = p.add_run(body); rb.font.name = "Times New Roman"; rb.font.size = Pt(9.5); rb.font.color.rgb = CHARCOAL
        doc.add_paragraph().paragraph_format.space_after = Pt(4.0)

    def table(doc, caption, headers, rows, widths, aligns=None, fs=8.1):
        cp = doc.add_paragraph(); cp.paragraph_format.space_before = Pt(6.0); cp.paragraph_format.space_after = Pt(2.6); cp.paragraph_format.keep_with_next = True
        rl = cp.add_run(caption.split("—")[0].strip() + (" — " if "—" in caption else ""))
        rl.font.name = "Times New Roman"; rl.font.size = Pt(9.0); rl.font.bold = True; rl.font.color.rgb = NAVY
        if "—" in caption:
            rr = cp.add_run(caption.split("—", 1)[1].strip()); rr.font.name = "Times New Roman"; rr.font.size = Pt(9.0); rr.font.italic = True; rr.font.color.rgb = CHARCOAL
        t = doc.add_table(rows=1 + len(rows), cols=len(headers)); t.alignment = WD_TABLE_ALIGNMENT.CENTER; no_tbl_bdr(t)
        amap = {"l": WD_ALIGN_PARAGRAPH.LEFT, "c": WD_ALIGN_PARAGRAPH.CENTER, "r": WD_ALIGN_PARAGRAPH.RIGHT}
        al = aligns or (["l"] + ["c"] * (len(headers) - 1))
        hr = t.rows[0]; tbl_hdr(hr); cant_split(hr)
        for j, ht in enumerate(headers):
            c = hr.cells[j]; c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER; shd(c, LIGHT_BG); mar(c, 58, 58, 50, 50)
            bdr(c, top=(12, RULE_HEX), bottom=(8, NAVY_HEX))
            p = c.paragraphs[0]; p.alignment = amap[al[j]]; p.paragraph_format.space_after = Pt(0); p.paragraph_format.line_spacing = 1.05; p.paragraph_format.keep_with_next = True
            r = p.add_run(ht); r.font.name = "Times New Roman"; r.font.size = Pt(fs); r.font.bold = True; r.font.color.rgb = NAVY
        for i, rv in enumerate(rows):
            row = t.rows[i + 1]; cant_split(row); last = i == len(rows) - 1; hi = rv[0].startswith("★")
            cv = list(rv)
            if hi: cv[0] = cv[0].lstrip("★ ")
            for j, v in enumerate(cv):
                c = row.cells[j]; c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                if hi: shd(c, "EBF3F9")
                elif i % 2 == 1: shd(c, ALT_ROW)
                mar(c, 42, 42, 50, 50); bdr(c, bottom=(12, RULE_HEX) if last else (2, "E2E8F0"))
                p = c.paragraphs[0]; p.alignment = amap[al[j]]; p.paragraph_format.space_after = Pt(0); p.paragraph_format.line_spacing = 1.05
                r = p.add_run(str(v)); r.font.name = "Times New Roman"; r.font.size = Pt(fs)
                r.font.bold = hi or (j == 0 and len(headers) <= 3); r.font.color.rgb = CHARCOAL
        col_w(t, widths)
        doc.add_paragraph().paragraph_format.space_after = Pt(4.0)

    def fig(doc, path: Path, width_in: float, label: str, cap: str):
        pi = doc.add_paragraph(); pi.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pi.paragraph_format.space_before = Pt(6.0); pi.paragraph_format.space_after = Pt(2.5); pi.paragraph_format.keep_with_next = True
        pi.add_run().add_picture(str(path), width=Inches(width_in))
        pc = doc.add_paragraph(); pc.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pc.paragraph_format.left_indent = Inches(0.16); pc.paragraph_format.right_indent = Inches(0.16)
        pc.paragraph_format.space_before = Pt(0.5); pc.paragraph_format.space_after = Pt(6.5); pc.paragraph_format.line_spacing = 1.11
        rl = pc.add_run(label + "  "); rl.font.name = "Times New Roman"; rl.font.size = Pt(8.9); rl.font.bold = True; rl.font.color.rgb = NAVY
        rc = pc.add_run(cap); rc.font.name = "Times New Roman"; rc.font.size = Pt(8.9); rc.font.italic = True; rc.font.color.rgb = CHARCOAL

    doc = Document()
    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = Pt(10.1)
    doc.styles["Normal"].font.color.rgb = CHARCOAL
    sec = doc.sections[0]
    sec.page_width = Inches(8.5); sec.page_height = Inches(11.0)
    sec.left_margin = Inches(0.78); sec.right_margin = Inches(0.78)
    sec.top_margin = Inches(0.60); sec.bottom_margin = Inches(0.60)
    sec.header_distance = Inches(0.30); sec.footer_distance = Inches(0.30)
    sec.different_first_page_header_footer = True

    # Running header pages 2+
    hdr = sec.header; hp0 = hdr.paragraphs[0]
    ht = hdr.add_table(rows=1, cols=2, width=Inches(6.94)); no_tbl_bdr(ht)
    cl, cr = ht.cell(0, 0), ht.cell(0, 1)
    mar(cl, 0, 38, 0, 30); mar(cr, 0, 38, 30, 0); bdr(cl, bottom=(4, "94A3B8")); bdr(cr, bottom=(4, "94A3B8"))
    pl = cl.paragraphs[0]; pl.paragraph_format.space_after = Pt(0)
    rl = pl.add_run("Aerospace Descent & Flight Control Research Series  •  OpenFOAM CFD Study (v2.1)")
    rl.font.name = "Times New Roman"; rl.font.size = Pt(8.2); rl.font.italic = True; rl.font.color.rgb = MUTED
    pr = cr.paragraphs[0]; pr.alignment = WD_ALIGN_PARAGRAPH.RIGHT; pr.paragraph_format.space_after = Pt(0)
    rr = pr.add_run("Kasisomayajula (2026)"); rr.font.name = "Times New Roman"; rr.font.size = Pt(8.2); rr.font.italic = True; rr.font.color.rgb = MUTED
    col_w(ht, [5.14, 1.80]); hp0._element.getparent().remove(hp0._element)

    for ftr in (sec.first_page_footer, sec.footer):
        fp0 = ftr.paragraphs[0]
        ft = ftr.add_table(rows=1, cols=2, width=Inches(6.94)); no_tbl_bdr(ft)
        cl, cr = ft.cell(0, 0), ft.cell(0, 1)
        mar(cl, 38, 0, 0, 30); mar(cr, 38, 0, 30, 0); bdr(cl, top=(4, "94A3B8")); bdr(cr, top=(4, "94A3B8"))
        pl = cl.paragraphs[0]; pl.paragraph_format.space_after = Pt(0)
        rl = pl.add_run("SRM Institute of Science and Technology  •  CFD-Informed Rocket Landing Study")
        rl.font.name = "Times New Roman"; rl.font.size = Pt(8.4); rl.font.color.rgb = MUTED
        pr = cr.paragraphs[0]; pr.alignment = WD_ALIGN_PARAGRAPH.RIGHT; pr.paragraph_format.space_after = Pt(0)
        rp = pr.add_run(); rp.font.name = "Times New Roman"; rp.font.size = Pt(8.7); rp.font.color.rgb = CHARCOAL; add_page_num(rp)
        col_w(ft, [5.84, 1.10]); fp0._element.getparent().remove(fp0._element)

    # ---- PAGE 1 MASTHEAD ----
    mast = doc.add_table(rows=1, cols=2); mast.alignment = WD_TABLE_ALIGNMENT.CENTER; no_tbl_bdr(mast)
    mc_l, mc_r = mast.cell(0, 0), mast.cell(0, 1)
    mc_l.vertical_alignment = WD_ALIGN_VERTICAL.CENTER; mc_r.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    mar(mc_l, 0, 75, 0, 50); mar(mc_r, 0, 75, 20, 0); bdr(mc_l, bottom=(14, RULE_HEX)); bdr(mc_r, bottom=(14, RULE_HEX))
    mp = mc_l.paragraphs[0]; mp.paragraph_format.space_after = Pt(1.0); mp.paragraph_format.line_spacing = 1.14
    r = mp.add_run("Aerospace Descent & Flight Control Research Series\n"); r.font.name = "Times New Roman"; r.font.size = Pt(11.6); r.font.bold = True; r.font.color.rgb = CHARCOAL
    r = mp.add_run("Working Manuscript — CFD-Informed Simulation Study (Not Yet Peer-Reviewed)\n"); r.font.name = "Times New Roman"; r.font.size = Pt(9.7); r.font.bold = True; r.font.color.rgb = NAVY
    r = mp.add_run("December 2026  |  OpenFOAM 14 (Steady + Full 3-D Transient) & Python Package  |  Version 2.1"); r.font.name = "Times New Roman"; r.font.size = Pt(8.7); r.font.color.rgb = MUTED
    mrp = mc_r.paragraphs[0]; mrp.alignment = WD_ALIGN_PARAGRAPH.RIGHT; mrp.paragraph_format.space_after = Pt(0)
    mrp.add_run().add_picture(str(ASSETS / "journal_crest.png"), width=Inches(0.76))
    col_w(mast, [5.94, 1.00])

    pt = doc.add_paragraph(); pt.paragraph_format.space_before = Pt(11); pt.paragraph_format.space_after = Pt(7); pt.paragraph_format.line_spacing = 1.14
    rt = pt.add_run("How Airflow Changes Rocket Landing Control: A Paired Comparison of Cascade PID and Hover-Linearized LQR Using OpenFOAM CFD")
    rt.font.name = "Times New Roman"; rt.font.size = Pt(16.4); rt.font.bold = True; rt.font.color.rgb = CHARCOAL

    pa = doc.add_paragraph(); pa.paragraph_format.space_after = Pt(6); pa.paragraph_format.line_spacing = 1.17; p_bot_bdr(pa, 6, "475569", 5)
    for txt, sz, b, it, col in [
        ("Sushanth Kasisomayajula\n", 11.2, True, False, CHARCOAL),
        ("Department of Aerospace Engineering, SRM Institute of Science and Technology, Kattankulathur, India\n", 9.6, False, False, CHARCOAL),
        ("Corresponding author: [insert institutional email before submission]", 9.0, False, True, MUTED),
    ]:
        r = pa.add_run(txt); r.font.name = "Times New Roman"; r.font.size = Pt(sz); r.font.bold = b; r.font.italic = it; r.font.color.rgb = col

    pm = doc.add_paragraph(); pm.paragraph_format.space_before = Pt(3); pm.paragraph_format.space_after = Pt(7); pm.paragraph_format.line_spacing = 1.20; p_bot_bdr(pm, 6, "475569", 5)
    for lbl, val in [
        ("Manuscript date: ", "December 2026 (Version 2.1 — includes full 3-D transient OpenFOAM 14 verification)\n"),
        ("Suggested citation: ", "Kasisomayajula, S. (2026). How Airflow Changes Rocket Landing Control: A Paired Comparison of Cascade PID and Hover-Linearized LQR Using OpenFOAM CFD. Working Manuscript, SRMIST, pp. 1–12.\n"),
        ("Data & code package: ", "[insert public repository URL and archived release ID before submission]  |  Local folder: rocket_cfd_study/"),
    ]:
        rl = pm.add_run(lbl); rl.font.name = "Times New Roman"; rl.font.size = Pt(8.8); rl.font.bold = True; rl.font.color.rgb = CHARCOAL
        rv = pm.add_run(val); rv.font.name = "Times New Roman"; rv.font.size = Pt(8.8); rv.font.color.rgb = MUTED

    # ---- ABSTRACT ----
    h1(doc, "Abstract", sb=7.0)
    bp(doc,
       "Reusable rockets land backward, engine-first, so the engine must balance the tall vehicle upright while steering it onto a target pad. "
       "Earlier work compared two common autopilot methods — a cascade proportional-integral-derivative (PID) controller and a hover-linearized "
       "discrete-time linear-quadratic regulator (LQR) — on a flat two-dimensional (2-D) rocket simulation that used random sideways pushes instead "
       "of real airflow. In this study, we replace that gap with real airflow data from 22 OpenFOAM 14 virtual wind-tunnel runs around a clean, "
       "representative reusable-rocket shape (6.00 m tall, 1.00 m wide, 2,000 kg starting mass, without fins or exhaust plume): 21 steady-state "
       "runs (15 angles from 0° to 90°, three mesh zoom levels from 21,681 to 596,761 cells, speed and symmetry checks) plus one full 3-D "
       "time-accurate (transient PIMPLE) crosswind simulation (α = 90°, 97,312 cells, 100 saved frames over 2.00 s, no mirror wall).",
       sa=4.2, size=9.7)
    bp(doc,
       "For every angle below 85°, air hitting the wider tail pushes its balance of air force below the rocket's center of gravity, creating a "
       "strong tipping-over twist (peaking at Cm = +2.196 at 45°). The new full 3-D transient crosswind check removes a steady-state axial jump "
       "at 90° (CA drops from +0.399 to −0.044), confirms the air-force balance point sits at 2.913 m (within 3.8 cm of the rocket's 2.951 m "
       "geometric center), and measures 33.8% higher sidewind drag (892.9 N vs. 667.1 N steady; startup peak 1,378.6 N at 0.08 s) with damped "
       "side-force oscillations (Fy = −10.0 to +7.3 N after 1.0 s). When we connect the aerodynamic database to realistic random side winds "
       "(300 matched flight pairs), the accuracy winner flips: in calm air LQR lands closer (0.130 m vs. 0.392 m; both 300/300), whereas under "
       "crosswinds (w₀ ~ N(0, 6 m/s) with gusts) PID lands 299/300 (99.67%, mean miss 0.721 m) and LQR drops to 271/300 (90.33%, mean miss "
       "2.117 m). All 30 failures missed only the 5 m sideways limit. A wind-speed sweep (100 pairs/level, 0–18 m/s) places the crossover "
       "between 0 and 3 m/s and shows LQR plunging from 92% (9 m/s) to 12% (12 m/s). Gain inspection explains why: neither pilot has a sideways "
       "memory term, and our PID steers 4.12× firmer on sideways position and 3.72× firmer on side speed. Sensitivity checks up to 1.5× stronger "
       "air loads bracket the full 3-D transient drag difference and confirm the exact same ranking. These results describe the tested model and "
       "tunings, not universal controller superiority.",
       sa=4.8, size=9.7)
    pkw = doc.add_paragraph(); pkw.paragraph_format.space_after = Pt(5.5)
    r = pkw.add_run("Keywords: "); r.font.name = "Times New Roman"; r.font.size = Pt(9.3); r.font.bold = True; r.font.color.rgb = CHARCOAL
    r = pkw.add_run("reusable rocket landing; OpenFOAM 14 CFD; transient 3-D crosswind; tail-first aerodynamics; cascade PID; LQR; thrust-vector control; paired simulation"); r.font.name = "Times New Roman"; r.font.size = Pt(9.3); r.font.italic = True; r.font.color.rgb = CHARCOAL

    callout(doc, "What Is New in Version 2.1:",
            "Added a full 3-D time-accurate OpenFOAM 14 crosswind run (Openfoam sim results/, 97,312 cells, 100 real frames over 2.00 s, "
            "251 force samples) with NO symmetry wall. It eliminates the small steady-state anomaly at 90° (CA: +0.399 → −0.044), moves the "
            "balance point right onto the rocket's geometric centroid (2.913 m vs. 2.951 m), and measures +33.8% higher sidewind drag — "
            "which sits cleanly inside our existing 1.5× aero uncertainty test.")

    # ---- SECTION 1 & 2 ----
    h1(doc, "1. Introduction")
    bp(doc,
       "Bringing a spent rocket booster safely back to the ground is one of the hardest balancing problems in modern engineering. "
       "Unlike an airplane with wings that glide forward, a reusable rocket booster falls backward — engine nozzle first — toward a flat pad. "
       "To survive touchdown, the onboard flight computer must tilt the rocket engine (thrust-vector control, or TVC) to steer sideways, "
       "keep the tall body upright, and slow down smoothly to a gentle stop right at ground level. Even in a flat two-dimensional (2-D) plane, "
       "every motion is coupled: tilting to push sideways also changes how much engine push holds the rocket up against gravity.")
    bp(doc,
       "Two classic autopilot methods are widely used for this job. Cascade PID (proportional-integral-derivative) splits the task into simple "
       "layered loops: one controls vertical speed, another chooses a tilt angle to fix sideways drift, and an inner loop swings the engine "
       "nozzle to hit that tilt. LQR (linear-quadratic regulation) uses a simplified straight-line math model around hovering flight to compute "
       "one balanced steering rule across all measurements at once. Prior studies have compared thrust-vector controllers during boost [1], "
       "coupled guidance with robust descent control [2], and explored gain-scheduled LQR [3]. Here, the honest contribution is a controlled, "
       "paired test upgrading our earlier vacuum-only draft with real 3-D OpenFOAM 14 airflow data — both steady across 0°–90° and time-accurate "
       "in pure 3-D crosswind — fed straight back into the exact same controller comparison.")

    h1(doc, "2. Research Question and Study Scope")
    callout(doc, "Main Research Question:",
            "How do real air forces and tipping twists (from OpenFOAM airflow simulations) affect the landing accuracy, touchdown speed, tilt, "
            "fuel use, and success rate of our cascade PID and hover-linearized LQR controllers — and does adding airflow change which controller performs better?")
    bul(doc, "What IS included:", "Sealed 3-D rocket STL model; 21 steady 3-D OpenFOAM 14 runs (0°–90°, mesh check, speed check, mirror check); 1 full 3-D transient 100-frame crosswind run (Openfoam sim results/, 0–2.00 s); height-varying air density; relative-wind math; shrinking fuel mass; engine/gimbal bounds; matched random flight pairs; and bootstrap/Wilson confidence ranges.")
    bul(doc, "What is NOT included:", "No active exhaust fire plume pushing against oncoming air; no grid fins or landing legs; no transient runs yet at angles below 90°; no 3-D motion in the flight controller; no sensor noise, computer delays, bending walls, or fuel sloshing; and no flight hardware test.")

    # ---- SECTION 3 ----
    h1(doc, "3. Rocket Shape and Size (3-D STL Model)")
    bp(doc,
       "Because the earlier draft defined a generic planar vehicle (2,000 kg starting mass, 2,500 kg·m² spin resistance, 2.00 m lever arm) "
       "without naming a commercial rocket, we built a matching generic axisymmetric demonstrator (6.00 m tall, 1.00 m wide, no fins, closed "
       "plume-off nozzle cap) via generate_rocket_stl.py. Two binary STL orientations were saved: +X tail-to-nose for OpenFOAM and +Z upright "
       "for CAD/ParaView viewing. Both are completely watertight with zero broken edges.")
    fig(doc, ASSETS / "fig0_rocket_geometry_diagram.png", 5.75, "Figure 1.",
        "Side-view blueprint of the representative reusable rocket (6.00 m tall, 1.00 m wide, closed engine cap). Oncoming air flows upward "
        "from the nozzle toward the nose during tail-first descent. Hinge at x = 0.55 m and starting CG at x = 2.55 m match the baseline 2.00 m lever arm.")
    table(doc, "Table 1 — Dimensions and Surface Quality Checks of the Rocket 3-D STL Model",
          ["Part or Check", "Value / Station", "Plain-English Note"],
          [
              ["Total height (L) / width (D)", "6.00 m / 1.00 m", "Slenderness L/D = 6.0; reference length Lref = 1.00 m"],
              ["Head-on circle area (Sref)", f"{geom['S_ref_m2']:.4f} m²", "Cross-section area used to compute force scores"],
              ["Closed bell nozzle & lip", "0.00 – 0.42 m", "Flat plume-off cap + parabolic outer bell taper"],
              ["Engine collar & boattail", "0.42 – 1.05 m", "Smooth flare joining narrow engine to 1.00 m tank"],
              ["Main tank / ogive nose", "1.05 – 4.60 / 4.60 – 6.00 m", "Cylindrical tank + smooth rounded-tip ogive nose"],
              ["Gimbal hinge / starting CG", "x = 0.55 m / x = 2.55 m", "Exact 2.00 m steering lever arm (matches baseline)"],
              ["Triangles / vertices", f"{geom['mesh_verification']['triangles']:,} / {geom['mesh_verification']['vertices']:,}", "Watertight shell: zero leaks, zero bad edges"],
              ["Volume / surface area", f"{geom['mesh_verification']['enclosed_volume_m3']:.3f} m³ / {geom['mesh_verification']['wetted_surface_area_m2']:.3f} m²", "Geometric centroid sits at x = 2.951 m (above CG)"],
          ], [2.10, 1.56, 3.28], ["l", "c", "l"], fs=8.0)

    # ---- SECTION 4 ----
    h1(doc, "4. OpenFOAM 14 Virtual Wind Tunnel Setup & Checks")
    bp(doc,
       "All 22 OpenFOAM 14 runs (21 steady + 1 full 3-D transient) executed in WSL2 Ubuntu 24.04 on 8 CPU cores using the exact same rocket STL. "
       "Steady runs used a half-domain mirror shortcut (y ≥ 0, 48 × 18 × 36 m box, blockage 0.06% at 0° and 0.31% at 90°), k-omega SST "
       "turbulence (ρ = 1.225 kg/m³, ν = 1.50 × 10⁻⁵ m²/s, 2% background turbulence), and outer freestream boundaries so every angle reused "
       "one mesh cleanly. The new transient run removed the mirror wall entirely so wakes could swing left and right freely (Section 5.2).")
    fig(doc, ASSETS / "fig_workflow_diagram.png", 6.72, "Figure 2.",
        "Five-step workflow linking the sealed 3-D rocket STL, 22 OpenFOAM 14 airflow runs (21 steady + 1 full 3-D transient), "
        "aerodynamic table, Python flight simulator, and paired PID-versus-LQR comparison.")

    h2(doc, "4.1 Grid-Zoom Check (Mesh Independence Study)")
    m_rows = []
    for _, r in df_mesh.iterrows():
        lbl = "★ Medium (used)" if r["Mesh"] == "medium" else r["Mesh"].title()
        m_rows.append([lbl, f"{int(r['Cells']):,}", f"{r['solve_time_s']:.0f} s", f"{r['MaxSkewness']:.2f}",
                       f"{r['yPlus_avg']:.1f}", f"{r['CD']:.4f}", f"{r['Cm_OF']:.4f}",
                       f"{r['CD_diff_vs_fine_pct']:+.1f}%", f"{r['Cm_diff_vs_fine_pct']:+.1f}%"])
    table(doc, "Table 2 — Grid-Zoom (Mesh Independence) Check at 20 m/s Wind and 6° Angle",
          ["Grid", "Cells", "Solve Time", "Max Skew", "Avg y⁺", "Drag CD", "Twist Cm", "CD vs. Fine", "Cm vs. Fine"],
          m_rows, [1.18, 0.72, 0.68, 0.64, 0.62, 0.70, 0.70, 0.85, 0.85], ["l", "r", "r", "c", "c", "c", "c", "r", "r"], fs=8.0)
    bp(doc,
       f"Drag CD converges monotonically (0.3703 → 0.3282 → 0.2954; apparent order p = {gci['CD']['p_order']:.2f}, Roache fine-mesh GCI = "
       f"{gci['CD']['GCI_fine_pct']:.2f}%, medium-mesh GCI = {gci['CD']['GCI_medium_pct']:.2f}%). Twisting score Cm sits within 0.7155–0.7657 "
       f"(6.6% difference Medium vs. Fine). Wall-function y⁺ averages 468.6 (Medium) and 364.3 (Fine), noted honestly in Section 10.")

    h2(doc, "4.2 Wind-Speed, Mirror, and Math-Consistency Checks")
    re_rows = [[f"{r['U_m_s']:.0f} m/s", f"{r['Re_D']/1e6:.2f} × 10⁶", f"{r['CA']:.4f}", f"{r['CN']:.4f}",
                f"{r['Cm_OF']:.4f}", f"{r['CD']:.4f}", f"{r['viscous_drag_share_pct']:.1f}%"] for _, r in df_re.iterrows()]
    table(doc, "Table 3 — Wind-Speed (Reynolds Number) Check at 6° Angle",
          ["Wind Speed", "Reynolds No. (ReD)", "Axial CA", "Side CN", "Twist Cm", "Drag CD", "Friction Share"],
          re_rows, [0.95, 1.35, 0.88, 0.88, 0.88, 0.90, 1.10], ["c"] * 7, fs=8.0)
    bul(doc, "Speed check:", "From 5 to 30 m/s (6× speed span), twist Cm shifts less than 1.0% (0.7104 → 0.7173) and drag CD eases 5.4%.")
    bul(doc, "Mirror & rotation checks:", f"Testing −6° vs. +6° matched CA within 0.03% and flipped CN and Cm cleanly (within 0.06%). At 0°, CN = +0.00003 and Cm = −0.00015. Body-to-wind rotation residual matched OpenFOAM's output to ΔCD = {cval['max_body_vs_wind_CD_residual']:.2e}, ΔCL = {cval['max_body_vs_wind_CL_residual']:.2e}.")

    # ---- SECTION 5 ----
    h1(doc, "5. Aerodynamic Results: Steady Sweep & Full 3-D Transient Run")
    bp(doc,
       "Figure 3 maps centerline pressure Cp (red = strong push inward, blue = suction pulling outward) across six flow angles. "
       "Figure 4 plots normalized air speed |U|/U∞ and flow paths, showing the dark-purple separated wake expand dramatically "
       "from a small tail bubble at 0° to a full-cylinder dead-air pocket at 90°.")
    fig(doc, FIGS / "fig1_pressure_contours.png", 6.72, "Figure 3.",
        "OpenFOAM 14 steady centerline pressure maps (20 m/s wind). Red zones push inward; blue zones pull outward. Strong pressure shifts "
        "from the flat bottom nozzle (0°) onto the entire lower cylinder wall (60° and 90°).")
    fig(doc, FIGS / "fig2_velocity_flowfield.png", 6.62, "Figure 4.",
        "OpenFOAM 14 steady velocity magnitude and streamlines (20 m/s wind). Dark purple pockets highlight slow, separated wake regions.")

    h2(doc, "5.1 Full 15-Angle Steady Aerodynamic Table (0° to 90°)")
    a_rows = []
    for _, r in df_aero.iterrows():
        xcp = "—" if not np.isfinite(r["x_cp_m"]) or abs(r["CN"]) < 0.05 else f"{r['x_cp_m']:.2f} m"
        a_rows.append([f"{int(r['Alpha_deg'])}°", f"{r['CA']:+.3f}", f"{r['CN']:+.3f}", f"{r['Cm_OF']:+.3f}",
                       f"{r['CD']:.3f}", f"{r['CL']:+.3f}", xcp, f"{r['viscous_drag_share_pct']:.1f}%", f"{r['yPlus_avg']:.0f}"])
    table(doc, "Table 4 — Steady Full-Body OpenFOAM 14 Database (20 m/s, Sref = 0.7854 m², Lref = 1.00 m, CG = 2.55 m)",
          ["Angle α", "Axial CA", "Side CN", "Twist Cm", "Drag CD", "Lift CL", "Balance xCP", "Friction %", "Avg y⁺"],
          a_rows, [0.64, 0.78, 0.78, 0.78, 0.74, 0.74, 0.88, 0.82, 0.78], ["c"] * 9, fs=7.8)
    bp(doc,
       "Across 2°–85°, positive Cm confirms tail-first static instability (peaking at +2.196 at 45°): air pushing the blunt tail and "
       "pulling suction on the tapered nose creates a destabilizing Munk couple — the exact reason real reusable boosters add top grid fins. "
       "Extra fill-in cases at 80° and 85° resolved the smooth sign flip where xCP marches past CG (2.53 m at 85° vs. 2.55 m CG).")
    fig(doc, FIGS / "fig3_aero_database.png", 6.72, "Figure 5.",
        "Updated OpenFOAM 14 aerodynamic database with gold stars (★) showing the new full 3-D transient α = 90° check (t = 2.00 s): "
        "(a) body-frame scores CA, CN, Cm; (b) wind-frame CD, CL; (c) xCP/L reaching the geometric centroid line (0.492); "
        "(d) pressure vs. friction split; (e) 3-level mesh study; and (f) Reynolds-number check.")

    h2(doc, "5.2 New Full 3-D Transient Crosswind Check (Openfoam sim results/)")
    bp(doc,
       "A steady mirror-plane simulation at y = 0 blocks air from swinging left and right across the rocket's centerline — which suppresses "
       "natural alternating wake shedding at pure sidewind (α = 90°). To verify our 90° physics directly, we built and ran a full 3-D "
       "time-accurate OpenFOAM 14 PIMPLE simulation (k-omega SST URANS, second-order backward time stepping, 97,312 cells, max skewness "
       "1.12, zero mirror walls, box 18 × 20 × 22 m) at U∞ = 20 m/s (+Z crosswind), saving 100 full 3-D flow frames from t = 0.00 to 2.00 s "
       "(every 0.02 s) and 251 force samples. All outputs and the 1920×1080 H.264 wake video are archived in Openfoam sim results/.")
    table(doc, "Table 5 — Steady Half-Domain vs. Full 3-D Transient Check at Pure Crosswind (α = 90°, 20 m/s)",
          ["Quantity", "Steady Half-Domain (52k)", "Full 3-D Transient (97k, t=2 s)", "Change / Physical Meaning"],
          [
              ["Axial force Fx (CA)", f"{tsum['steady_half_a90_Fx_N']:+.1f} N ({tsum['steady_half_a90_CA']:+.3f})", f"{tsum['final_Fx_N']:+.1f} N ({tsum['final_CA']:+.3f})", "Fixes 90° steady step → physically near zero"],
              ["Crosswind drag Fz (CD)", f"{tsum['steady_half_a90_Fz_N']:.1f} N ({tsum['steady_half_a90_CN_CD']:.3f})", f"{tsum['final_Fz_N']:.1f} N ({tsum['final_CN_CD']:.3f})", f"{tsum['diff_Fz_transient_vs_steady_pct']:+.1f}% (within 1.5× aero check)"],
              ["Pitching moment My (Cm)", f"{tsum['steady_half_a90_My_Nm']:.1f} N·m ({tsum['steady_half_a90_Cm_OF']:+.3f})", f"{tsum['final_My_Nm']:.1f} N·m ({tsum['final_Cm_OF']:+.3f})", f"{tsum['diff_My_transient_vs_steady_pct']:+.1f}%, confirms negative flip"],
              ["Balance point xCP", f"{tsum['steady_half_a90_x_cp_m']:.3f} m", f"{tsum['final_x_cp_m']:.3f} m", "Within 3.8 cm of centroid (2.951 m)!"],
              ["Lateral wake force Fy", "0 N (blocked by wall)", f"{tsum['late_1s_Fy_min_N']:+.1f} to {tsum['late_1s_Fy_max_N']:+.1f} N (t ≥ 1 s)", f"Startup peak {tsum['peak_Fy_signed_N']:+.1f} N; std 4.7 N late"],
              ["Startup peak drag Fz", "Not captured (steady)", f"{tsum['startup_peak_Fz_N']:.1f} N at t = {tsum['startup_peak_Fz_t_s']:.2f} s", "Pressure surge when crosswind first hits"],
          ], [1.55, 1.58, 1.72, 2.09], ["l", "c", "c", "l"], fs=7.8)
    bp(doc,
       "Three physically satisfying findings emerge from Table 5 and Figure 6. First, removing the mirror wall eliminated the odd CA = +0.399 "
       "step seen in steady α = 90°, bringing axial force down to −8.4 N (CA = −0.044). Second, the air-force balance point moved from 3.135 m "
       "to 2.913 m — right on the rocket's true geometric center (2.951 m, just 3.8 cm off!). Third, full 3-D crosswind drag settled at "
       "892.9 N (avg 901.3 N over t = 1.5–2.0 s, 33.8% higher than steady half-domain; pressure 890.4 N + friction 2.5 N). Notably, standard "
       "k-omega SST URANS adds high eddy viscosity at ReD = 1.33 × 10⁶, so after the strong startup surge (Fy up to +83.0 N, Fz up to 1,378.6 N), "
       "late-time lateral oscillations damped to ±5–10 N rather than continuous large-amplitude Kármán vortex shedding.")
    fig(doc, FIGS / "fig6_transient_crosswind.png", 6.72, "Figure 6.",
        "Full 3-D transient OpenFOAM 14 crosswind simulation (α = 90°, 20 m/s, 97,312 cells, t = 0–2.00 s): (a) fuel-tank cross-section "
        "speed and vorticity contours; (b) side-profile pressure map Cp; (c) live crosswind drag Fz(t) and side force Fy(t) vs. steady "
        "half-domain reference (dashed); and (d) pitching moment My(t) and axial force Fx(t) collapsing to ~0 N as expected.")

    # ---- SECTION 6 ----
    h1(doc, "6. Connecting Air Forces to the Flight Simulation")
    bp(doc,
       "At every 0.02 s step (50 updates/s), the Python simulator (rocket_cfd_coupled.py) computes incoming relative air V_inf = V_air − V_rocket "
       "using height-varying air density ρ(z) (1.167 to 1.225 kg/m³) and dynamic pressure q = ½·ρ(z)·|V_inf|², interpolates (CA, CN, Cm) "
       "from the 15-angle steady database via a smooth overshoot-free 0.05° lookup table (PchipInterpolator), and applies exact body-to-world "
       "forces and pitching moment (with right-handed sign alignment M_a = −sign(U_Z)·q·S_ref·L_ref·C_m − Δx_CG·F_N).")
    bul(doc, "Cascade PID (unchanged from baseline):", "Vertical PI+feed-forward (kp,v = 1.8, ki,v = 0.035), lateral tilt demand θ_ref = −0.012·x − 0.10·vx (capped ±15°), inner attitude loop (kp,θ = 2.5, kd,θ = 1.8). NO sideways integral memory term.")
    bul(doc, "Hover-linearized LQR (unchanged from baseline):", "Designed at hover (m₀ = 2,000 kg, I₀ = 2,500 kg·m², NO air forces), normalized Q = diag(1, 1, 1.5, 2, 5, 1), R = diag(1, 1), fixed gain table (spectral radius 0.99763). NO sideways integral memory term.")
    bul(doc, "Verification checks:", "Reproduced baseline draft identically (PID 300/300, 0.544 m; LQR 299/300, 1.246 m). Sign, mirror-symmetry (0.00e+00), CG-shift (0.00e+00), and dt-convergence checks (0.01 vs 0.005 s: |Δerr| ≤ 0.032 m, mass residual < 6.6×10⁻¹² kg) all passed cleanly.")

    # ---- SECTION 7 & 8 ----
    h1(doc, "7. Simulation Experiment Plan")
    table(doc, "Table 6 — Summary of the Six Paired Flight Experiments (|x| ≤ 5 m, speed ≤ 3 m/s, tilt ≤ 5°)",
          ["Experiment", "Pairs", "Airflow", "Wind / Disturbance Setup", "Question Answered"],
          [
              ["Exp 1: Baseline check", "300", "OFF", "Draft OU accel. (σ = 0.15 m/s²)", "Matches original draft identically?"],
              ["Exp 5: Draft + aero", "300", "ON", "Draft OU accel. (no wind speed)", "Effect of drag without real wind?"],
              ["Exp 2: Calm air (2×2)", "300", "OFF vs ON", "Zero outdoor wind (0 m/s)", "Effect of self-motion air drag alone?"],
              ["★ Exp 3: Real wind (2×2)", "300", "OFF vs ON", "Steady w₀ ~ N(0, 6) + gusts σg = 2.5 m/s", "PRIMARY TEST: wind + CFD ranking?"],
              ["Exp 4: Wind-speed sweep", "100 / lvl", "ON", "Mean Vw = 0, 3, 6, 9, 12, 15, 18 m/s", "Exact failure wind speed?"],
              ["Exp 6: Uncertainty checks", "100 / lvl", "ON", "0.5×–1.5× aero; CG ±0.25 m", "Robust to 3-D/mesh/plume gaps?"],
          ], [1.55, 0.64, 0.72, 1.98, 2.05], ["l", "c", "c", "l", "l"], fs=7.9)

    h1(doc, "8. Main Flight-Simulation Results")
    key_conds = [
        ("exp1_baseline_ou_no_aero", "Exp 1: Baseline OU, No Aero"),
        ("exp5_baseline_ou_with_aero", "Exp 5: Baseline OU, CFD Aero"),
        ("exp2_calm_no_aero", "Exp 2: Calm Air, No Aero"),
        ("exp2_calm_cfd_aero", "Exp 2: Calm Air, CFD Aero"),
        ("exp3_wind_no_aero", "Exp 3: Wind, No Aero (Case A)"),
        ("exp3_wind_cfd_aero", "★ Exp 3: Wind, CFD Aero (Case B)"),
    ]
    s_rows = []
    for key, label in key_conds:
        for ctrl in ("PID", "LQR"):
            r = df_sum[(df_sum["Condition"] == key) & (df_sum["Controller"] == ctrl)].iloc[0]
            pfx = "★ " if key == "exp3_wind_cfd_aero" else ""
            s_rows.append([f"{pfx}{label}" if ctrl == "PID" else "", ctrl,
                           f"{int(r['Successes'])}/{int(r['Runs'])} ({r['SuccessRate_pct']:.1f}%)",
                           f"[{r['SuccessRate_Wilson95_low']:.1f}, {r['SuccessRate_Wilson95_high']:.1f}]",
                           f"{r['LandingError_m_mean']:.3f}", f"{r['TouchdownVelocity_m_s_mean']:.3f}",
                           f"{r['TouchdownTilt_deg_mean']:.3f}", f"{r['PropellantUsed_kg_mean']:.2f}",
                           f"{r['MaxAbsUnwrappedPitch_deg_mean']:.2f}", f"{r['MaxAlpha_deg_mean']:.1f}°"])
    table(doc, "Table 7 — Main Paired Flight Results Across All 300-Pair Conditions",
          ["Condition", "Pilot", "Successes", "95% Wilson CI", "Miss (m)", "Speed (m/s)", "Tilt (°)", "Fuel (kg)", "Max |θ| (°)", "Peak α"],
          s_rows, [1.76, 0.44, 0.88, 0.88, 0.56, 0.62, 0.48, 0.56, 0.42, 0.34], ["l", "c", "c", "c", "r", "r", "r", "r", "r", "c"], fs=7.5)

    p_rows = []
    for key, label in key_conds:
        r = df_pair[df_pair["Condition"] == key].iloc[0]
        p_rows.append([("★ " if key == "exp3_wind_cfd_aero" else "") + label,
                       f"{r['SuccessDiff_LQR_minus_PID_pp']:+.2f} pp",
                       f"[{r['SuccessDiff_boot95_low_pp']:+.2f}, {r['SuccessDiff_boot95_high_pp']:+.2f}]",
                       f"{r['LandingError_m_diff_mean']:+.3f} m",
                       f"[{r['LandingError_m_diff_boot95_low']:+.3f}, {r['LandingError_m_diff_boot95_high']:+.3f}]",
                       f"{r['PropellantUsed_kg_diff_mean']:+.2f} kg",
                       f"{r['MaxAbsUnwrappedPitch_deg_diff_mean']:+.2f}°"])
    table(doc, "Table 8 — Direct Paired Differences: LQR Minus PID (10,000 Bootstrap Resamples)",
          ["Condition", "Δ Success", "95% CI (pp)", "Δ Miss Error", "95% CI (m)", "Δ Fuel", "Δ Max |θ|"],
          p_rows, [1.82, 0.72, 1.06, 0.78, 1.12, 0.72, 0.72], ["l", "r", "c", "r", "c", "r", "r"], fs=7.8)

    bp(doc,
       "In calm air (Exp 2) and wind without airflow (Exp 3 Case A), LQR lands 3–4× closer than PID (0.095–0.130 m vs. 0.392–0.431 m). "
       "Adding real OpenFOAM airflow to real side wind (Exp 3 Case B) flips the winner completely: PID lands 299/300 (99.67%, 0.721 m miss) "
       "vs. LQR 271/300 (90.33%, 2.117 m miss). Contingency count: both succeeded 271, PID only 28, LQR only 0, neither 1. Every single "
       "failure (1 PID, 29 LQR) exceeded only the 5.0 m sideways position limit. Meanwhile, Exp 5 (drag without wind speed) barely shifted "
       "error (Δ < 0.003 m), proving real relative-wind coupling is what drives the reversal.")
    fig(doc, FIGS / "fig4_trajectories.png", 6.66, "Figure 7.",
        "One matched flight (Trial 1) under physical wind comparing Case A (no airflow, dashed) against Case B (OpenFOAM CFD, solid).")

    h2(doc, "8.1 Crosswind Sweep (100 Pairs/Level) & 3-D Uncertainty Check")
    ws_rows = []
    for vw in sorted(df_ws["MeanWindSpeed_m_s"].unique()):
        rp = df_ws[(df_ws["MeanWindSpeed_m_s"] == vw) & (df_ws["Controller"] == "PID")].iloc[0]
        rl = df_ws[(df_ws["MeanWindSpeed_m_s"] == vw) & (df_ws["Controller"] == "LQR")].iloc[0]
        ws_rows.append([f"{vw:.0f} m/s",
                        f"{rp['SuccessRate_pct']:.0f}% [{rp['SuccessRate_Wilson95_low']:.1f}–{rp['SuccessRate_Wilson95_high']:.1f}]",
                        f"{rl['SuccessRate_pct']:.0f}% [{rl['SuccessRate_Wilson95_low']:.1f}–{rl['SuccessRate_Wilson95_high']:.1f}]",
                        f"{rp['LandingError_m_mean']:.2f} m", f"{rl['LandingError_m_mean']:.2f} m",
                        f"{rp['MaxAeroForce_N_mean']:.0f} / {rl['MaxAeroForce_N_mean']:.0f} N",
                        f"{rp['MaxAeroMoment_Nm_mean']:.0f} / {rl['MaxAeroMoment_Nm_mean']:.0f} N·m"])
    table(doc, "Table 9 — Crosswind-Speed Sensitivity With OpenFOAM Airflow (100 Pairs per Wind Speed)",
          ["Mean Wind", "PID Success [95% CI]", "LQR Success [95% CI]", "PID Miss", "LQR Miss", "Peak Force (P/L)", "Peak Twist (P/L)"],
          ws_rows, [0.74, 1.38, 1.38, 0.72, 0.72, 0.98, 1.02], ["c", "c", "c", "r", "r", "c", "c"], fs=7.8)

    u_rows = []
    for key, label in [
        ("exp6_aero_0.5x", "0.5× air force & twist (weaker air)"),
        ("exp6_aero_1.0x", "1.0× nominal steady OpenFOAM table"),
        ("exp6_aero_1.5x", "1.5× air force & twist (brackets 3-D +33.8%!)"),
        ("exp6_cg_minus_0.25m", "Balance point shifted −0.25 m (toward tail)"),
        ("exp6_cg_plus_0.25m", "Balance point shifted +0.25 m (toward nose)"),
    ]:
        rp = df_uc[(df_uc["Condition"] == key) & (df_uc["Controller"] == "PID")].iloc[0]
        rl = df_uc[(df_uc["Condition"] == key) & (df_uc["Controller"] == "LQR")].iloc[0]
        u_rows.append([label, f"{int(rp['Successes'])}/100", f"{rp['LandingError_m_mean']:.3f} m",
                       f"{int(rl['Successes'])}/100", f"{rl['LandingError_m_mean']:.3f} m", f"{rp['MaxAeroMoment_Nm_mean']:.0f} N·m"])
    table(doc, "Table 10 — Airflow-Strength & Balance-Point Uncertainty Checks (100 Pairs, Exp 3 Wind)",
          ["Uncertainty Test", "PID OK", "PID Miss", "LQR OK", "LQR Miss", "Mean Peak |Ma| (PID)"],
          u_rows, [2.78, 0.68, 0.80, 0.68, 0.80, 1.20], ["l", "c", "r", "c", "r", "r"], fs=7.9)
    bp(doc,
       "Notice the powerful connection to Section 5.2: the new full 3-D transient crosswind drag (+33.8% higher than steady half-domain) "
       "falls comfortably inside our 1.5× (+50%) uncertainty test — where PID still lands 100/100 (0.860 m) and LQR drops to 82/100 (2.993 m)! "
       "Across 0–15 m/s winds, exactly 0.00% of time steps exceeded α = 90° (only 0.01%–0.05% at 18 m/s).")
    fig(doc, FIGS / "fig5_controller_comparison.png", 6.76, "Figure 8.",
        "Complete statistical comparison: (a)–(d) Exp 3 distributions (300 pairs); (e) crosswind-speed success rates with 95% Wilson CIs "
        "(100 pairs/level); and (f) mean landing error across aero-scale (0.5×–1.5×) and CG-shift (±0.25 m) uncertainty tests.")

    # ---- SECTION 9, 10, 11, 12 ----
    h1(doc, "9. Plain-English Discussion: Why Did the Winner Flip?")
    table(doc, "Table 11 — Effective Steering Strength Comparison (Unsaturated Gains)",
          ["State Measurement", "Cascade PID", "Hover-Linearized LQR", "PID ÷ LQR Ratio"],
          [
              ["Sideways position error (x → gimbal)", "0.0300 rad/m", "0.00729 rad/m", "4.12× firmer"],
              ["Sideways speed error (vx → gimbal)", "0.2500 rad/(m/s)", "0.06714 rad/(m/s)", "3.72× firmer"],
              ["Tilt error (θ → gimbal)", "2.50 rad/rad", "2.18 rad/rad", "1.15× firmer"],
              ["Spin rate (ω → gimbal)", "1.80 rad/(rad/s)", "0.95 rad/(rad/s)", "1.90× firmer"],
          ], [2.54, 1.45, 1.55, 1.40], ["l", "c", "c", "c"], fs=8.2)
    bp(doc,
       "Without a sideways integral \"memory\" term, any autopilot fighting steady side wind must leave a small drift offset proportional to "
       "the inverse of its sideways stiffness. Because our hover-linearized LQR was tuned softly (x scale = 20 m, Qx = 1) with no air model, "
       "it steers 4.12× softer in position and 3.72× softer in side speed — great for gentle calm-air fuel savings (−1.16 kg), disastrous above "
       "9 m/s crosswind. This does NOT prove PID is universally better than LQR; adding integral action, wind estimation, or tighter/gain-scheduled "
       "LQR weights would directly address that drift.")

    h1(doc, "10. Honest Limits of This Study")
    bul(doc, "Coupled table uses steady 15-angle runs:", "Only α = 90° has been verified in full 3-D transient flow so far (Openfoam sim results/). Extending transient runs across 0°–85° — ideally with eddy-resolving DES/LES rather than URANS — is future work.")
    bul(doc, "URANS wake damping:", "At ReD = 1.33 × 10⁶, k-omega SST URANS dampens late-time alternating Kármán shedding (±5–10 N vs. +83 N startup peak).")
    bul(doc, "Engine exhaust plume off:", "Hot retro-propulsive exhaust strongly alters base pressure and drag; our closed nozzle cap models plume-off air only.")
    bul(doc, "Wall-layer resolution (y⁺):", "Average y⁺ (468.6 Medium, 364.3 Fine) sits at the upper end of standard wall-function guidelines.")
    bul(doc, "Simplified vehicle & hardware:", "Generic finless body, constant Isp = 300 s, linear inertia scaling, flat 2-D flight equations, no sensor noise or gimbal lag, and unchanged baseline controller tunings.")

    h1(doc, "11. Conclusions and Next Steps")
    bul(doc, "1.", "Across 2°–85°, tail-first airflow generates a strong overturning twist (peak Cm = +2.196 at 45°), crossing zero near 85°.")
    bul(doc, "2.", "The new full 3-D transient α = 90° run (100 frames, 97,312 cells) resolves the steady axial jump (CA: +0.399 → −0.044), confirms xCP = 2.913 m (3.8 cm from centroid), and reveals +33.8% higher sidewind drag (892.9 N, startup peak 1,378.6 N).")
    bul(doc, "3.", "Coupling OpenFOAM airflow to real side wind reverses the accuracy winner: PID 299/300 (0.721 m) vs. LQR 271/300 (2.117 m), driven by PID's ~4× firmer sideways feedback. Even at 1.5× air loads, the ranking holds.")
    bul(doc, "4.", "Next steps: (a) test integral and gain-scheduled LQR with matched tuning; (b) add active exhaust plume and grid fins in OpenFOAM; (c) run DES/LES transient sweeps across oblique angles into a full 3-D simulator.")

    h1(doc, "12. Plain-Language Glossary of Key Terms")
    table(doc, "Table 12 — Everyday Translations of Technical Words",
          ["Term", "Simple Meaning"],
          [
              ["Angle of attack (α)", "Angle between the rocket spine and oncoming wind (0° = straight tail-first, 90° = pure side wind)."],
              ["Center of gravity (CG) / pressure (xCP)", "Weight balance point (2.55 m) vs. air-force balance point along the rocket body."],
              ["CFD / OpenFOAM 14", "Computer virtual wind tunnel; OpenFOAM 14 is a free, open-source CFD toolbox."],
              ["Drag / Axial / Normal (CD, CA, CN)", "Dimensionless force scores pushing against wind, along the spine, or sideways."],
              ["Mesh / GCI", "Tiny 3-D air cells around the rocket; GCI estimates leftover grid error."],
              ["Steady vs. Transient (PIMPLE)", "Steady solves one average snapshot; transient marches step-by-step in real time (100 frames)."],
              ["URANS / k-omega SST", "Turbulence recipe capturing average wakes and startup surges while smoothing fast fine eddies."],
              ["Wilson / Bootstrap 95% CI", "Margins of statistical uncertainty around success rates and paired differences."],
          ], [2.05, 4.89], ["l", "l"], fs=8.0)

    h1(doc, "Acknowledgments")
    bp(doc, "The author thanks the academic supervisors and laboratory staff of SRM Institute of Science and Technology who supported this research project. [Confirm names before submission.]")

    h1(doc, "Data and Code Availability")
    bp(doc, "All STL files, steady and transient OpenFOAM 14 cases (including Openfoam sim results/), CSV/JSON datasets, verification logs, HD MP4 video, and interactive Plotly dashboard are stored in rocket_cfd_study/. [Insert public GitHub/Zenodo DOI before submission.]")

    h1(doc, "Declaration of Competing Interests")
    bp(doc, "The author declares no competing financial or personal interests. [Confirm before submission.]")

    # ---- AI DISCLOSURE (per user's previous request!) ----
    h1(doc, "Declaration of Generative AI and AI-Assisted Technologies in the Manuscript Preparation Process")
    bp(doc,
       "During the preparation of this work, the author used Google Antigravity (powered by Gemini) to assist with generating parametric "
       "rocket geometry and STL export scripts, setting up and automating steady and transient OpenFOAM 14 simulation case files, writing "
       "Python scripts for CFD data parsing, coupled flight simulation, statistical analysis, plotting, and HD video rendering, drafting "
       "and simplifying manuscript prose for clarity, and formatting the Word document. All aerodynamic simulations and flight-control "
       "trials were executed directly in OpenFOAM 14 and Python on the author's local workstation rather than fabricated by the AI tool. "
       "After using this tool, the author reviewed, checked, and edited the code, numerical outputs, figures, references, and manuscript "
       "text as needed and takes full responsibility for the accuracy and integrity of the final publication.")

    h1(doc, "References")
    for ref in [
        "[1] L. Sopegno, P. Livreri, M. Stefanovic, and K. P. Valavanis, \"Thrust Vector Controller Comparison for a Finless Rocket,\" Machines, vol. 11, no. 3, art. 394, 2023. https://doi.org/10.3390/machines11030394.",
        "[2] A. De Oliveira and M. Lavagna, \"Coupling of Advanced Guidance and Robust Control for the Descent and Precise Landing of Reusable Launchers,\" Aerospace, vol. 11, no. 11, art. 914, 2024. https://doi.org/10.3390/aerospace11110914.",
        "[3] I. Tariq, M. Wasim, and M. U. Sohail, \"Design of a Gain-Scheduled LQR Controller for Landing of a Reusable Launch Vehicle,\" Processes, vol. 14, art. 2458, 2026. https://doi.org/10.3390/pr14152458.",
        "[4] A. E. Bryson and Y.-C. Ho, Applied Optimal Control: Optimization, Estimation, and Control. New York: Hemisphere Publishing, 1975.",
        "[5] G. P. Sutton and O. Biblarz, Rocket Propulsion Elements, 9th ed. Hoboken, NJ: Wiley, 2016.",
        "[6] S. Houari et al., \"PID vs LQR controller for tilt rotor airplane,\" International Journal of Electrical and Computer Engineering, vol. 10, no. 6, pp. 6309–6318, 2020. https://doi.org/10.11591/ijece.v10i6.pp6309-6318.",
        "[7] F. R. Menter, \"Two-Equation Eddy-Viscosity Turbulence Models for Engineering Applications,\" AIAA Journal, vol. 32, no. 8, pp. 1598–1605, 1994.",
        "[8] I. B. Celik et al., \"Procedure for Estimation and Reporting of Uncertainty Due to Discretization in CFD Applications,\" Journal of Fluids Engineering, vol. 130, no. 7, art. 078001, 2008.",
        "[9] OpenFOAM Foundation, OpenFOAM v14 User Guide (incompressibleFluid / foamRun, kOmegaSST, PIMPLE, snappyHexMesh, and forces function objects), https://openfoam.org/, accessed December 2026.",
    ]:
        p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pf = p.paragraph_format; pf.left_indent = Inches(0.26); pf.first_line_indent = Inches(-0.26); pf.space_after = Pt(2.6); pf.line_spacing = 1.11
        r = p.add_run(ref); r.font.name = "Times New Roman"; r.font.size = Pt(8.9); r.font.color.rgb = CHARCOAL

    h1(doc, "Appendix A. Project File & Reproducibility Map")
    table(doc, "Table A1 — Key Deliverables Inside rocket_cfd_study/",
          ["Item", "Path", "Purpose"],
          [
              ["Rocket STLs", "geometry/rocket_vtvl_body*.stl", "Watertight binary STL (+X OpenFOAM & +Z CAD)"],
              ["Steady Reference Case", "openfoam_case_reference/", "OpenFOAM 14 steady template dictionaries"],
              ["★ 3-D Transient Case & Video", "Openfoam sim results/", "100-frame rocket.foam + forces + HD MP4"],
              ["Steady Aero Database", "data/aero_database.csv", "15-angle CA, CN, Cm, CD, CL, xCP table"],
              ["★ Transient Summary Data", "data/transient_alpha90_*.{csv,json}", "251 force samples + steady vs. 3-D comparison"],
              ["Mesh Study & GCI", "data/mesh_independence_*.{csv,json}", "Coarse/Medium/Fine results + Roache GCI"],
              ["Coupled Flight Simulator", "rocket_cfd_coupled.py", "Runs all 6 paired experiments + checks"],
              ["Updated Figures (v2.1)", "figures/fig1..fig6 + *.mp4", "Includes ★ updated Fig 3 & new Fig 6"],
              ["Interactive Dashboard", "figures/cfd_rocket_dashboard.html", "Tabbed Plotly explorer + embedded wake video"],
          ], [1.80, 2.48, 2.66], ["l", "l", "l"], fs=7.8)

    doc.save(str(PAPER_OUT))
    print(f"Saved updated paper DOCX: {PAPER_OUT} ({PAPER_OUT.stat().st_size:,} bytes)")


# ==============================================================================
# DOCUMENT 2: 8TH-GRADER EXPLAINER (UPDATED WITH 3-D TRANSIENT MOVIE DATA!)
# ==============================================================================
def build_kid_doc(tsum: dict) -> None:
    DARK = RGBColor(0x1E, 0x29, 0x3B)
    BLUE = RGBColor(0x17, 0x69, 0xAA)
    CORAL = RGBColor(0xD1, 0x49, 0x5B)
    GREEN = RGBColor(0x1E, 0x7F, 0x4E)
    MUTED = RGBColor(0x47, 0x55, 0x69)
    BLUE_HEX, DARK_HEX, CORAL_HEX, GREEN_HEX, GOLD_HEX = "1769AA", "0F2F44", "D1495B", "2B9348", "D97706"

    def pt(doc, text, size=10.5, bold=False, italic=False, color=DARK, sa=5.5, sb=0.0):
        p = doc.add_paragraph(); pf = p.paragraph_format; pf.space_before = Pt(sb); pf.space_after = Pt(sa); pf.line_spacing = 1.20
        r = p.add_run(text); r.font.name = "Calibri"; r.font.size = Pt(size); r.font.bold = bold; r.font.italic = italic; r.font.color.rgb = color
        return p

    def banner(doc, tag, title, hex_c=BLUE_HEX):
        t = doc.add_table(rows=1, cols=2); t.alignment = WD_TABLE_ALIGNMENT.CENTER; no_tbl_bdr(t)
        c0, c1 = t.cell(0, 0), t.cell(0, 1); c0.vertical_alignment = c1.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        shd(c0, hex_c); shd(c1, "F1F5F9"); mar(c0, 72, 72, 85, 85); mar(c1, 72, 72, 125, 95); bdr(c1, bottom=(8, hex_c))
        p0 = c0.paragraphs[0]; p0.alignment = WD_ALIGN_PARAGRAPH.CENTER; p0.paragraph_format.space_after = Pt(0); p0.paragraph_format.keep_with_next = True
        r0 = p0.add_run(tag); r0.font.name = "Calibri"; r0.font.size = Pt(10.5); r0.font.bold = True; r0.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        p1 = c1.paragraphs[0]; p1.paragraph_format.space_after = Pt(0); p1.paragraph_format.keep_with_next = True
        r1 = p1.add_run(title); r1.font.name = "Calibri"; r1.font.size = Pt(12.6); r1.font.bold = True; r1.font.color.rgb = DARK
        col_w(t, [0.98, 5.92]); cant_split(t.rows[0])
        sp = doc.add_paragraph(); sp.paragraph_format.space_after = Pt(4.0); sp.paragraph_format.keep_with_next = True

    def box(doc, label, text, bg="EFF6FF", acc=BLUE_HEX, lcol=BLUE):
        t = doc.add_table(rows=1, cols=1); t.alignment = WD_TABLE_ALIGNMENT.CENTER; no_tbl_bdr(t)
        c = t.cell(0, 0); shd(c, bg); mar(c, 92, 92, 145, 130); bdr(c, left=(28, acc), top=(4, "CBD5E1"), bottom=(4, "CBD5E1"), right=(4, "CBD5E1"))
        p = c.paragraphs[0]; p.paragraph_format.space_after = Pt(0); p.paragraph_format.line_spacing = 1.18
        rl = p.add_run(label + "  "); rl.font.name = "Calibri"; rl.font.size = Pt(10.3); rl.font.bold = True; rl.font.color.rgb = lcol
        rt = p.add_run(text); rt.font.name = "Calibri"; rt.font.size = Pt(10.0); rt.font.color.rgb = DARK
        col_w(t, [6.90]); cant_split(t.rows[0]); doc.add_paragraph().paragraph_format.space_after = Pt(5.0)

    def bul(doc, lead, text, col=BLUE):
        p = doc.add_paragraph(); pf = p.paragraph_format; pf.left_indent = Inches(0.28); pf.first_line_indent = Inches(-0.15)
        pf.space_after = Pt(3.2); pf.line_spacing = 1.16
        rb = p.add_run("▸  "); rb.font.name = "Calibri"; rb.font.size = Pt(10.2); rb.font.bold = True; rb.font.color.rgb = col
        if lead:
            rl = p.add_run(lead + " "); rl.font.name = "Calibri"; rl.font.size = Pt(10.1); rl.font.bold = True; rl.font.color.rgb = DARK
        rt = p.add_run(text); rt.font.name = "Calibri"; rt.font.size = Pt(10.1); rt.font.color.rgb = DARK

    def tbl(doc, headers, rows, widths, hh=BLUE_HEX, al=None, fs=9.0):
        t = doc.add_table(rows=1 + len(rows), cols=len(headers)); t.alignment = WD_TABLE_ALIGNMENT.CENTER; no_tbl_bdr(t)
        amap = {"l": WD_ALIGN_PARAGRAPH.LEFT, "c": WD_ALIGN_PARAGRAPH.CENTER, "r": WD_ALIGN_PARAGRAPH.RIGHT}
        al = al or (["l"] + ["c"] * (len(headers) - 1))
        hr = t.rows[0]; tbl_hdr(hr); cant_split(hr)
        for j, h in enumerate(headers):
            c = hr.cells[j]; c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER; shd(c, hh); mar(c, 68, 68, 72, 72)
            p = c.paragraphs[0]; p.alignment = amap[al[j]]; p.paragraph_format.space_after = Pt(0); p.paragraph_format.keep_with_next = True
            r = p.add_run(h); r.font.name = "Calibri"; r.font.size = Pt(fs); r.font.bold = True; r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        for i, rv in enumerate(rows):
            row = t.rows[i + 1]; cant_split(row); star = rv[0].startswith("★"); vals = list(rv)
            if star: vals[0] = vals[0].lstrip("★ ")
            for j, v in enumerate(vals):
                c = row.cells[j]; c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                if star: shd(c, "FEF3C7")
                elif i % 2 == 1: shd(c, "F8FAFC")
                mar(c, 55, 55, 72, 72); bdr(c, bottom=(6 if i == len(rows) - 1 else 2, "CBD5E1"))
                p = c.paragraphs[0]; p.alignment = amap[al[j]]; p.paragraph_format.space_after = Pt(0); p.paragraph_format.line_spacing = 1.11
                r = p.add_run(str(v)); r.font.name = "Calibri"; r.font.size = Pt(fs); r.font.bold = star or (j == 0 and len(headers) <= 3); r.font.color.rgb = DARK
        col_w(t, widths); doc.add_paragraph().paragraph_format.space_after = Pt(5.0)

    def pic(doc, path: Path, width_in: float, label: str, desc: str):
        pi = doc.add_paragraph(); pi.alignment = WD_ALIGN_PARAGRAPH.CENTER; pi.paragraph_format.space_before = Pt(4); pi.paragraph_format.space_after = Pt(2); pi.paragraph_format.keep_with_next = True
        pi.add_run().add_picture(str(path), width=Inches(width_in))
        pc = doc.add_paragraph(); pc.paragraph_format.left_indent = Inches(0.18); pc.paragraph_format.right_indent = Inches(0.18)
        pc.paragraph_format.space_after = Pt(6.5); pc.paragraph_format.line_spacing = 1.13
        rl = pc.add_run(label + "  "); rl.font.name = "Calibri"; rl.font.size = Pt(9.2); rl.font.bold = True; rl.font.color.rgb = BLUE
        rb = pc.add_run(desc); rb.font.name = "Calibri"; rb.font.size = Pt(9.1); rb.font.italic = True; rb.font.color.rgb = MUTED

    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"; doc.styles["Normal"].font.size = Pt(10.5); doc.styles["Normal"].font.color.rgb = DARK
    sec = doc.sections[0]; sec.page_width = Inches(8.5); sec.page_height = Inches(11.0)
    sec.left_margin = Inches(0.80); sec.right_margin = Inches(0.80); sec.top_margin = Inches(0.62); sec.bottom_margin = Inches(0.60)
    sec.different_first_page_header_footer = True
    for ftr in (sec.first_page_footer, sec.footer):
        fp0 = ftr.paragraphs[0]; ft = ftr.add_table(rows=1, cols=2, width=Inches(6.90)); no_tbl_bdr(ft)
        cl, cr = ft.cell(0, 0), ft.cell(0, 1); mar(cl, 38, 0, 0, 35); mar(cr, 38, 0, 35, 0)
        bdr(cl, top=(6, BLUE_HEX)); bdr(cr, top=(6, BLUE_HEX))
        pl = cl.paragraphs[0]; pl.paragraph_format.space_after = Pt(0)
        rl = pl.add_run("Rocket Landing Research — Explained Simply (8th-Grade Edition v2.1)  •  Sushanth Kasisomayajula")
        rl.font.name = "Calibri"; rl.font.size = Pt(8.5); rl.font.color.rgb = MUTED
        pr = cr.paragraphs[0]; pr.alignment = WD_ALIGN_PARAGRAPH.RIGHT; pr.paragraph_format.space_after = Pt(0)
        rp = pr.add_run("Page "); rp.font.name = "Calibri"; rp.font.size = Pt(8.5); rp.font.color.rgb = MUTED
        rn = pr.add_run(); rn.font.name = "Calibri"; rn.font.size = Pt(8.7); rn.font.bold = True; rn.font.color.rgb = BLUE; add_page_num(rn)
        col_w(ft, [5.80, 1.10]); fp0._element.getparent().remove(fp0._element)

    # HERO
    hero = doc.add_table(rows=1, cols=1); hero.alignment = WD_TABLE_ALIGNMENT.CENTER; no_tbl_bdr(hero)
    hc = hero.cell(0, 0); shd(hc, DARK_HEX); mar(hc, 210, 200, 210, 210); bdr(hc, bottom=(36, CORAL_HEX))
    pk = hc.paragraphs[0]; pk.paragraph_format.space_after = Pt(5)
    rk = pk.add_run("PLAIN-ENGLISH GUIDE  •  8TH-GRADE EDITION (v2.1 — WITH NEW 3-D MOVIE DATA!)"); rk.font.name = "Calibri"; rk.font.size = Pt(9.3); rk.font.bold = True; rk.font.color.rgb = RGBColor(0x90, 0xCA, 0xF9)
    pth = hc.add_paragraph(); pth.paragraph_format.space_after = Pt(6); pth.paragraph_format.line_spacing = 1.12
    rth = pth.add_run("How Do You Land a Giant Rocket Backwards in the Wind?"); rth.font.name = "Calibri"; rth.font.size = Pt(23.5); rth.font.bold = True; rth.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    psh = hc.add_paragraph(); psh.paragraph_format.space_after = Pt(0); psh.paragraph_format.line_spacing = 1.2
    rsh = psh.add_run("My entire rocket-landing & OpenFOAM wind-tunnel paper — updated with our brand-new 100-frame 3-D movie simulation, explained with broomsticks, soccer goalies, and zero scary math!"); rsh.font.name = "Calibri"; rsh.font.size = Pt(11.3); rsh.font.italic = True; rsh.font.color.rgb = RGBColor(0xE2, 0xE8, 0xF0)
    col_w(hero, [6.90]); cant_split(hero.rows[0]); doc.add_paragraph().paragraph_format.space_after = Pt(4)

    cards = doc.add_table(rows=1, cols=3); cards.alignment = WD_TABLE_ALIGNMENT.CENTER; no_tbl_bdr(cards)
    for j, (big, desc, bg, bdr_c) in enumerate([
        ("22 WIND TESTS", "21 steady snapshots (0°–90°) + 1 brand-new 100-frame 3-D moving wake movie!", "EBF5FB", BLUE_HEX),
        ("2 ROBOT PILOTS", "PID (fast goalie) vs. LQR (calm chess player) flying the exact same wind storms.", "FDEDEC", CORAL_HEX),
        ("1 BIG PLOT TWIST", "Without wind, LQR landed closer. Add real side wind + air, and PID won by a mile!", "EAFAF1", GREEN_HEX),
    ]):
        c = cards.cell(0, j); shd(c, bg); mar(c, 100, 100, 100, 100); bdr(c, top=(16, bdr_c), left=(6, "FFFFFF"), right=(6, "FFFFFF"), bottom=(4, "CBD5E1"))
        cp = c.paragraphs[0]; cp.alignment = WD_ALIGN_PARAGRAPH.CENTER; cp.paragraph_format.space_after = Pt(3)
        rb = cp.add_run(big); rb.font.name = "Calibri"; rb.font.size = Pt(11.0); rb.font.bold = True; rb.font.color.rgb = DARK
        cd = c.add_paragraph(); cd.alignment = WD_ALIGN_PARAGRAPH.CENTER; cd.paragraph_format.space_after = Pt(0); cd.paragraph_format.line_spacing = 1.14
        rd = cd.add_run(desc); rd.font.name = "Calibri"; rd.font.size = Pt(9.0); rd.font.color.rgb = MUTED
    col_w(cards, [2.30, 2.30, 2.30]); cant_split(cards.rows[0]); doc.add_paragraph().paragraph_format.space_after = Pt(5)

    banner(doc, "PART 1", "The Big Idea: Balancing a Giant Pencil Backwards!", BLUE_HEX)
    pt(doc, "Try balancing a broomstick upright on your palm — the second it leans, gravity tips it over faster and faster! Landing a reusable rocket is the exact same puzzle, except the \"pencil\" weighs 2,000 kg, stands 6 meters tall (~2 stories), falls backwards at 45 mph (20 m/s), and gets shoved by side winds.")
    box(doc, "WHAT MY RESEARCH ASKED:", "In my first draft I tested two robot pilots on a pretend rocket with NO real air. So I put my rocket inside a computer wind tunnel (OpenFOAM) to ask: when REAL air and side wind hit the rocket, does it change which robot pilot lands better?")

    banner(doc, "PART 2", "Meet the Rocket We Built (and Our 3-D File!)", DARK_HEX)
    pt(doc, "We spun a side drawing around like clay on a pottery wheel to make a completely sealed 3-D skin (STL file) made of 27,456 flat triangles — zero leaks! It has no fins and a closed bottom nozzle cap because we turned off the engine fire plume for this study.")
    pic(doc, ASSETS / "fig0_rocket_geometry_diagram.png", 5.80, "Meet Our Rocket:", "6 m tall, 1 m wide, falling engine-first so air rushes UP from the bottom nozzle toward the pointed nose!")

    banner(doc, "PART 3", "What Is OpenFOAM? (Our Computer Wind Tunnel!)", "2A7F9E")
    pt(doc, "Think of sticking your flat hand out a car window: hold it flat and air slides past; turn it sideways and WHOA — air slams it backward! OpenFOAM is a free, famous computer program that works like a giant virtual wind tunnel.")
    pic(doc, ASSETS / "fig_workflow_diagram.png", 6.65, "Our 5-Step Game Plan (Updated!):", "Now with 22 OpenFOAM runs — 21 steady snapshots PLUS 1 full 3-D 100-frame moving movie — feeding straight into our flight test!")
    pic(doc, FIGS / "fig1_pressure_contours.png", 6.55, "Air Pressure Maps:", "Red = air squishing HARD against the rocket; blue = gentle outward suction. Watch the red push move from the nozzle bottom (0°) onto the whole side wall (90°).")
    pic(doc, FIGS / "fig2_velocity_flowfield.png", 6.45, "Air Speed & Swirling Wakes:", "Green = fast air. Dark purple = slow, swirling dead-air pocket trapped behind the rocket — huge when wind slams sideways at 90°!")

    banner(doc, "PART 4", "The Weird Surprise Inside the Wind Tunnel!", GOLD_HEX)
    box(doc, "SURPRISE #1 — Falling Backwards Makes Rockets Want to Flip!",
        "Arrows fly nose-first with feathers at the back to keep them straight. Flip a rocket backwards and the wide flat tail hits air FIRST — pushing the rocket to tip over at every angle from 2° to 85°! That's why SpaceX adds grid fins near the TOP nose.",
        bg="FFFBEB", acc=GOLD_HEX, lcol=RGBColor(0x9A, 0x34, 0x12))
    pic(doc, FIGS / "fig3_aero_database.png", 6.60, "Updated Chart (Spot the Gold Stars!):",
        "Red triangles show tipping twist peaking at +2.20 (45°) then flipping past zero right at 85°. The brand-new GOLD STARS (★) at 90° come from our full 3-D movie simulation!")

    banner(doc, "PART 4B", "NEW! We Turned On the Real 3-D Movie Camera!", CORAL_HEX)
    pt(doc, "For our first 21 runs, we used a clever mirror shortcut (cutting the air box in half) and took still snapshot photos. For our brand-new test inside Openfoam sim results/, we REMOVED the mirror wall completely, used 97,312 full 3-D air boxes, and hit RECORD for 2 real seconds (100 saved frames) in pure 90° sidewind!")
    tbl(doc,
        ["What We Measured (90° Sidewind)", "Old Half Snapshot", "NEW Full 3-D Movie!", "Why That's So Cool"],
        [
            ["Up-down spine push", "+76.8 N (weird jump!)", "−8.4 N (almost zero!)", "Removing the wall fixed the weird jump!"],
            ["Sideways push (drag)", "667.1 N", "★ 892.9 N (+34% higher!)", "First splash hit 1,379 N at 0.08 s!"],
            ["Balance point of air", "3.14 m", "★ 2.91 m", "Just 3.8 cm from the true middle (2.95 m)!"],
            ["Side-to-side wobble", "Blocked by mirror wall", "−14 to +83 N", "Calmed to ±5–10 N after the big startup splash!"],
        ],
        [1.75, 1.38, 1.52, 2.25], hh=CORAL_HEX, al=["l", "c", "c", "l"], fs=8.7)
    pic(doc, FIGS / "vortex_shedding_hero_frame.png", 6.62, "Screenshot From Our Real 1080p HD Video!",
        "You can watch rocket_vortex_shedding_hd.mp4 right inside the figures folder! Top-left shows the wake behind the round fuel tank; top-right shows the red high-pressure cushion below the rocket; bottom charts tick forward live in real time!")
    pic(doc, FIGS / "fig6_transient_crosswind.png", 6.62, "Full 3-D Movie vs. Old Snapshot:",
        "The dashed lines show our old still snapshot; the solid curves show how drag (blue), side wobble (red), twist (orange), and spine push (green) actually moved over 2 full seconds!")

    banner(doc, "PART 5", "Meet Our Two Robot Pilots: PID vs. LQR", BLUE_HEX)
    tbl(doc,
        ["Pilot Nickname", "How It Thinks", "Superpower", "Weak Spot"],
        [
            ["PID (Quick Goalie)", "Fixes each job fast: speed, drift, tilt.", "Pushes back super hard against sidewind!", "Tilts more & burns a tiny bit extra fuel."],
            ["LQR (Calm Chess Player)", "Smooth math rule made while hovering.", "Saves a bit of fuel in calm air.", "Gentle sideways push — surprised by real wind!"],
        ],
        [1.52, 1.85, 1.80, 1.73], hh=DARK_HEX, al=["l", "l", "l", "l"], fs=8.9)

    banner(doc, "PART 6", "The Big Plot Twist: Real Wind Flipped the Winner!", GREEN_HEX)
    tbl(doc,
        ["Weather & Air Setup", "PID Safe Landings", "PID Miss", "LQR Safe Landings", "LQR Miss", "Closer?"],
        [
            ["Calm Day (NO air)", "300 / 300 (100%)", "0.40 m", "300 / 300 (100%)", "0.10 m", "LQR!"],
            ["Calm Day (REAL air)", "300 / 300 (100%)", "0.39 m", "300 / 300 (100%)", "0.13 m", "LQR!"],
            ["Windy Day (NO air)", "300 / 300 (100%)", "0.43 m", "300 / 300 (100%)", "0.10 m", "LQR!"],
            ["★ Windy Day (REAL air!)", "299 / 300 (99.7%)", "0.72 m", "271 / 300 (90.3%)", "2.12 m", "PID! (3×!)"],
        ],
        [1.92, 1.12, 0.78, 1.12, 0.78, 1.18], hh=GREEN_HEX, al=["l", "c", "c", "c", "c", "c"], fs=8.6)
    pic(doc, ASSETS / "fig_8th_grade_analogies.png", 6.65, "The Whole Story in One Picture:",
        "On calm days LQR's red bar is way shorter. Add real side wind + OpenFOAM air, and LQR's red bar rockets up to 2.12 m! Why? Look right: PID pushed 4.12× harder sideways!")
    pic(doc, FIGS / "fig4_trajectories.png", 6.50, "One Real Matched Flight (Trial 1):",
        "Both pilots curve back toward the bullseye (x = 0). As the rocket slows near the ground, the sidewind angle hits ~80°!")
    pic(doc, FIGS / "fig5_controller_comparison.png", 6.60, "The Full Scoreboard:",
        "Bottom-middle (e): LQR falls off a cliff after 9 m/s wind! Bottom-right (f): even at 1.5× stronger air (bigger than the +34% jump from our new 3-D movie!), PID still won 100/100 to 82/100!")

    banner(doc, "PART 7", "Quick Recap & 5-Question Quiz!", CORAL_HEX)
    bul(doc, "1.", "We built a sealed 3-D computer model of a 6-meter rocket that lands backwards.")
    bul(doc, "2.", "We ran 22 OpenFOAM wind-tunnel tests — 21 steady snapshots PLUS a brand-new 100-frame 3-D movie!")
    bul(doc, "3.", "The new 3-D movie fixed our 90° spine-push jump and landed the air balance point right on the rocket's true middle (2.91 m vs. 2.95 m).")
    bul(doc, "4.", "Adding REAL side wind flipped the winner: LQR won calm days, but PID crushed windy days (299/300 vs. 271/300) — even if air forces were 50% stronger!")
    bul(doc, "5.", "PID won because it pushed ~4× harder sideways — NOT because LQR is \"bad,\" just because our LQR was tuned gently without wind in mind!")
    box(doc, "MINI QUIZ (Check answers right below!):",
        "1) Why does a rocket falling tail-first want to flip?\n"
        "2) What improved when we removed the mirror wall in our brand-new 3-D movie?\n"
        "3) What do the gold stars (★) in our updated chart represent?\n"
        "4) Did our +34% stronger 3-D sidewind drag change who won the contest?\n"
        "5) Why did PID beat LQR in strong side winds?",
        bg="F8FAFC", acc=DARK_HEX, lcol=DARK)
    pt(doc, "Answers: (1) The wide flat tail hits air first, pushing the air balance below the weight balance. (2) Spine push dropped from +76.8 N to −8.4 N (~0), and the balance point landed at 2.91 m — right on the rocket's true middle! (3) The brand-new full 3-D transient 90° run at t = 2.00 s. (4) Nope — even at +50% (1.5×), PID still scored 100/100 vs. LQR's 82/100! (5) PID steered ~4× harder sideways and neither pilot had a sideways \"memory\" trick.",
       size=9.1, italic=True, color=MUTED)

    doc.save(str(KID_OUT))
    print(f"Saved updated 8th-grader DOCX: {KID_OUT} ({KID_OUT.stat().st_size:,} bytes)")


def main() -> None:
    df_mesh = pd.read_csv(DATA / "mesh_independence_summary.csv")
    df_aero = pd.read_csv(DATA / "aero_database.csv").sort_values("Alpha_deg")
    df_re = pd.read_csv(DATA / "aero_reynolds_check.csv").sort_values("Re_D")
    df_sum = pd.read_csv(DATA / "coupled_summary_all.csv")
    df_pair = pd.read_csv(DATA / "coupled_paired_comparisons.csv")
    df_ws = pd.read_csv(DATA / "wind_speed_sensitivity_cfd.csv")
    df_uc = pd.read_csv(DATA / "aero_uncertainty_sensitivity.csv")
    gci = json.loads((DATA / "mesh_independence_gci.json").read_text(encoding="utf-8"))
    geom = json.loads((ROOT / "geometry" / "rocket_geometry_spec.json").read_text(encoding="utf-8"))
    cval = json.loads((DATA / "cfd_validation_summary.json").read_text(encoding="utf-8"))
    tsum = json.loads((DATA / "transient_alpha90_summary.json").read_text(encoding="utf-8"))
    build_paper(df_mesh, df_aero, df_re, df_sum, df_pair, df_ws, df_uc, gci, geom, cval, tsum)
    build_kid_doc(tsum)


if __name__ == "__main__":
    main()
