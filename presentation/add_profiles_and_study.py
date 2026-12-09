import copy, sys
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_THEME_COLOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn

src, out = sys.argv[1], sys.argv[2]
IMG = '/home/user/work/img/'
p = Presentation(src)
S = p.slides
GRAY = RGBColor(0x56, 0x5C, 0x65)
GREEN = RGBColor(0x00, 0x7A, 0x3D)
RED = RGBColor(0xB5, 0x0E, 0x0E)

def setcolor(font, c):
    if isinstance(c, RGBColor): font.color.rgb = c
    else: font.color.theme_color = c

def tb(slide, x, y, w, h, paras, anchor=MSO_ANCHOR.TOP, name=None, align=PP_ALIGN.LEFT):
    """paras: list of list of (text, size, bold, color, italic)"""
    s = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name: s.name = name
    tf = s.text_frame; tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    for i, runs in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align
        for (t, sz, b, c, *it) in runs:
            r = para.add_run(); r.text = t
            r.font.size = Pt(sz); r.font.bold = b; r.font.italic = bool(it and it[0])
            setcolor(r.font, c)
    return s

def set_runs(shape, texts):
    """Replace text of existing runs paragraph by paragraph, keep formatting."""
    for para, t in zip(shape.text_frame.paragraphs, texts):
        if t is None: continue
        para.runs[0].text = t
        for r in para.runs[1:]: r._r.getparent().remove(r._r)

def shape(slide, name):
    return next(s for s in slide.shapes if s.name == name)

# ---------- slide 7: fill top matches ----------
s7 = S[6]
fills = {'Text 10': ('Original · 49.1%', 'Acute Care Nurses'),
         'Text 12': ('Variant · 48.1%', 'Paramedics'),
         'Text 16': ('Original · 52.3%', 'Chief Executives'),
         'Text 18': ('Variant · 52.1%', 'Bus and Truck Mechanics and Diesel Engine Specialists')}
for n, texts in fills.items():
    sh = shape(s7, n); set_runs(sh, texts)
    sh.text_frame.paragraphs[1].runs[0].font.size = Pt(14)
jx = {'Original': shape(s7, 'Jordan Rivera Original'), 'Variant': shape(s7, 'Jordan Rivera Variant')}
for who in ('Maya Thompson', 'Marcus Lee'):
    for kind in ('Original', 'Variant'):
        card = shape(s7, f'{who} {kind}')
        card._element.spPr.getparent().replace(card._element.spPr, copy.deepcopy(jx[kind]._element.spPr))
        card._element.spPr.find(qn('a:xfrm')).getparent()  # keep
# restore each card's own position (spPr copy brought Jordan's xfrm)
pos = {'Maya Thompson': 3.6, 'Marcus Lee': 6.7}
for who, x in pos.items():
    for kind, y in (('Original', 2.3), ('Variant', 3.55)):
        c = shape(s7, f'{who} {kind}'); c.left = Inches(x); c.top = Inches(y)

# ---------- eval slide (index 8) ----------
ev = S[8]
set_runs(shape(ev, 'Text 0'), ['Evaluation: tests and user study'])
set_runs(shape(ev, 'Text 4'), ['User study results'])
shape(ev, 'Text 4').top = Inches(2.0)
tiles = {'Metric 1': ('Text 6', '~90%', 'nDCG@10', 5.4, 2.4), 'Metric 2': ('Text 8', '~90%', 'Precision@10', 7.5, 2.4),
         'Metric 3': ('Text 10', '8/10', 'Expert gap rating (IT)', 5.4, 3.35), 'Metric 4': ('Text 12', 'High', 'User usefulness', 7.5, 3.35)}
solid = copy.deepcopy(jx['Original']._element.spPr.find(qn('a:ln')))
for m, (t, big, lab, x, y) in tiles.items():
    card = shape(ev, m); txt = shape(ev, t)
    ln = card._element.spPr.find(qn('a:ln')); ln.getparent().replace(ln, copy.deepcopy(solid))
    for sh in (card, txt):
        sh.top = Inches(y); sh.height = Inches(0.85)
    set_runs(txt, [big, lab])
    txt.text_frame.paragraphs[0].runs[0].font.size = Pt(24)
    txt.text_frame.paragraphs[1].runs[0].font.size = Pt(12)
tb(ev, 5.4, 4.3, 4.1, 0.8, [
    [('Expert: ', 11, True, MSO_THEME_COLOR.TEXT_2), ('IT hiring manager at Computacenter judged the gaps correct.', 11, False, GRAY)],
    [('Users: ', 11, True, MSO_THEME_COLOR.TEXT_2), ('shows what equivalent jobs require, career-change options, the gaps, and a starting point.', 11, False, GRAY)]],
    name='Study takeaways')

# ---------- new slides ----------
layout = S[7].slide_layout
title_sp = shape(S[7], 'Text 0')._element
num_sp = next(s for s in S[7].shapes if s.name.startswith('Slide Number'))._element

def new_slide(title, after_index):
    sl = p.slides.add_slide(layout)
    for sh in list(sl.shapes): sh._element.getparent().remove(sh._element)
    sl.shapes._spTree.append(copy.deepcopy(title_sp))
    sl.shapes._spTree.append(copy.deepcopy(num_sp))
    set_runs(shape(sl, 'Text 0'), [title])
    lst = p.slides._sldIdLst; el = lst[-1]; lst.remove(el); lst.insert(after_index + 1, el)
    return sl

# Slide A: Maya and Marcus screenshots
A = new_slide('Maya and Marcus: new skills, new career', 7)
cols = [(0.5, 'Maya Thompson', 'Army 68W Combat Medic', ('maya_orig', 'Original'), ('maya_var', 'Variant · + paramedic focus'),
         'Acute Care Nurses', 'Paramedics'),
        (5.05, 'Marcus Lee', '91B Mechanic → 92Y Supply', ('marcus_orig', 'Original'), ('marcus_var', 'Variant · + diesel & fleet focus'),
         'Chief Executives', 'Bus and Truck Mechanics and Diesel Engine Specialists')]
W = 4.45
for x, name, job, o, v, ot, vt in cols:
    tb(A, x, 1.1, W, 0.4, [[(name, 17, True, MSO_THEME_COLOR.TEXT_2), ('   ' + job, 12, False, GRAY)]])
    for (img, lab), y, t in ((o, 1.6, ot), (v, 3.15, vt)):
        tb(A, x, y, W, 0.25, [[(lab, 12, True, GRAY)]])
        from PIL import Image
        iw, ih = Image.open(IMG + img + '.png').size
        h = W * ih / iw
        pic = A.shapes.add_picture(IMG + img + '.png', Inches(x), Inches(y + 0.3), Inches(W), Inches(h))
        pic._element.nvPicPr.cNvPr.set('descr', f'Screenshot: {name} {lab.split(" ·")[0].lower()} profile, top match {t}')
        pic.line.color.rgb = RGBColor(0xC9, 0xD1, 0xDC); pic.line.width = Pt(0.75)
tb(A, 0.5, 4.92, 9.0, 0.25, [[('Same military jobs, a few confirmed skills changed: the top career changes for both.', 11, False, GRAY, True)]])

# Slide B: what changed, what moved
B = new_slide('Small edits, a different top career', 8)
hdr = ['', 'What the variant changed', 'New top match', 'Score', 'Coverage', 'Relevance']
rows = [
    ('Jordan', '+ security skills, CEH\n− hardware repair', 'Information Security Analysts', ('+2.2', '47.6→49.8'), ('+1.8', '30.8→32.6'), ('+2.7', '64.4→67.1')),
    ('Maya', '+ EMS tasks, Adv. EMT\n− teaching, Excel', 'Paramedics\n(was Acute Care Nurses)', ('−1.0', '49.1→48.1'), ('+0.7', '20.6→21.3'), ('−2.7', '77.7→75.0')),
    ('Marcus', '+ diesel tasks, ASE diesel\n− management, finance', 'Bus & Truck Mechanics\n(was Chief Executives)', ('−0.2', '52.3→52.1'), ('+2.7', '35.2→37.9'), ('−3.2', '69.5→66.3')),
]
rows[0] = ('Jordan', rows[0][1], 'Info Security Analysts\n(was Network Admins)', *rows[0][3:])
widths = [1.0, 2.45, 2.35, 1.05, 1.05, 1.1]
tbl = B.shapes.add_table(4, 6, Inches(0.5), Inches(1.2), Inches(sum(widths)), Inches(3.2)).table
for i, w in enumerate(widths): tbl.columns[i].width = Inches(w)
tbl.rows[0].height = Inches(0.4)
for r in range(1, 4): tbl.rows[r].height = Inches(0.93)
def cell(c, paras, fill=None):
    c.margin_left = c.margin_right = Inches(0.08); c.margin_top = c.margin_bottom = Inches(0.04)
    c.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf = c.text_frame; tf.word_wrap = True
    for i, runs in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        for (t, sz, b, col) in runs:
            rr = para.add_run(); rr.text = t; rr.font.size = Pt(sz); rr.font.bold = b; setcolor(rr.font, col)
    c.fill.solid()
    if fill is None: c.fill.background()
    else: c.fill.fore_color.rgb = fill
for i, h in enumerate(hdr):
    cell(tbl.cell(0, i), [[(h, 12, True, RGBColor(0xFF, 0xFF, 0xFF))]], fill=RGBColor(0x16, 0x2E, 0x51))
for r, row in enumerate(rows, start=1):
    bg = RGBColor(0xF1, 0xF3, 0xF6) if r % 2 else RGBColor(0xFF, 0xFF, 0xFF)
    cell(tbl.cell(r, 0), [[(row[0], 16, True, MSO_THEME_COLOR.TEXT_2)]], bg)
    cell(tbl.cell(r, 1), [[(l, 13, False, MSO_THEME_COLOR.TEXT_2)] for l in row[1].split('\n')], bg)
    l1, l2 = row[2].split('\n')
    cell(tbl.cell(r, 2), [[(l1, 14, True, MSO_THEME_COLOR.ACCENT_1)], [(l2, 11, False, GRAY)]], bg)
    for k in range(3):
        d, ft = row[3 + k]
        cell(tbl.cell(r, 3 + k), [[(d, 20, True, GREEN if d.startswith('+') else RED)], [(ft, 10, False, GRAY)]], bg)
tb(B, 0.5, 4.6, 9.0, 0.4, [[('Every variant gets a different top career; its score moves only 0.2–2.2 points.', 16, True, MSO_THEME_COLOR.ACCENT_1)]])

# ---------- notes ----------
notes = {
 1: None,
 2: "~25 s. Service members leave with years of real experience, but it's written as job codes like 25B or 68W. Three problems: the code hides the skills, it's hard to see which careers fit, and there's no plan for what to learn next.",
 4: "~25 s. The user enters their military job. The app suggests skills from the official MOS description and the person confirms each one; nothing is added automatically. All 1,016 civilian occupations are scored, gaps are broken out, and it finds programs near their ZIP code. Data: O*NET, CareerOneStop, public military sources and federal school data.",
 5: "~30 s. The score is explainable. For each skill held, O*NET importance is multiplied by how well the person's level meets the job's level. That's averaged in five categories: skills 30, knowledge 20, activities 20, tools 10, interests 10. Ranking blends that relevance 50/50 with coverage, the share of the job's important profile the person holds.",
 7: "~10 s. Three fictional demo profiles, each with a variant that keeps the same military jobs but changes a few confirmed skills. Jordan: Network Admins, then Information Security. Maya: Acute Care Nurses, then Paramedics. Marcus: Chief Executives, then Bus and Truck Mechanics.",
 8: "~15 s. Jordan, Army 25B, 29 skills: Network and Computer Systems Administrators at 47.6%. The variant adds security skills and certifications, 37 skills: Information Security Analysts at 49.8%.",
 9: "~15 s. The same holds for Maya and Marcus. Maya's original tops out at Acute Care Nurses; with prehospital and paramedic skills it's Paramedics. Marcus's two jobs give Chief Executives, driven by his supply leadership; with diesel and fleet skills it's Bus and Truck Mechanics.",
 10: "~20 s. What moved. Each variant swapped a handful of skills, and each got a different top career, while the top score moved at most 2.2 points. Coverage rose in all three because the added skills fit the new career. Relevance rose for Jordan but dipped for Maya and Marcus: the new careers fit more of their profile, but less deeply. The ranking follows the person, not just the job code.",
 11: "~30 s. 130 automated Python tests and 5 UI test suites cover the scoring math, data joins and edge cases; a missing required credential is always flagged. User study: nDCG and precision at 10 both came out close to 90%. An IT hiring manager at Computacenter rated the expert gap analysis 8 out of 10 and judged the gaps correct. Users shown sample profiles rated usefulness high: it shows what equivalent jobs require, the career-change options, the gaps, and gives them a starting point.",
 13: "~15 s. Career Insights sums up Jordan's top 25 matches: the fields they fall in, mostly computer and math; 11 ready with his associate's degree and 14 one education step away; and the strongest transferable skills versus the skills to build next.",
 14: "~10 s. You can also check a real job posting. Must-haves are pass/fail, graded criteria earn weighted credit, and scripting with no evidence shows Unknown instead of a guess.",
}
for idx, text in notes.items():
    if text is None: continue
    sl = p.slides[idx - 1]
    sl.notes_slide.notes_text_frame.text = text
p.save(out)
