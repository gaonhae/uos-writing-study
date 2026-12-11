import json, re
from pathlib import Path
import pymupdf

BASE = Path(__file__).resolve().parent
PAGES = BASE / 'pages'
OUT = BASE / '우리시대의글쓰기_clean_ocr.pdf'
FONT = '/System/Library/Fonts/Supplemental/AppleGothic.ttf'
SCALE = 0.5
DUP = 'millieBook-1795491081679.png'
RUNNING_HEADERS = {'어휘와 표현', '1. 글쓰기 시작하기'}

def normalize(raw):
    t = re.sub(r'^\d+\s*', '', raw.strip())
    t = re.sub(r'\s*\d+$', '', t).strip()
    return t

ocr = {r['file']: r for r in json.load(open(BASE / 'ocr.json'))}
files = sorted(PAGES.glob('*.png'), key=lambda p: int(re.search(r'(\d{13})', p.name).group(1)))
files = [f for f in files if f.name != DUP]
part_a = [f for f in files if int(re.search(r'(\d{13})', f.name).group(1)) < 1796000000000]
print('pages', len(files), 'part a', len(part_a), 'part b', len(files) - len(part_a))

font = pymupdf.Font(fontfile=FONT)
doc = pymupdf.open()
toc, seen = [], set()

for idx, f in enumerate(files):
    rec = ocr.get(f.name, {'lines': [], 'w': 1080, 'h': 2340})
    w_pt, h_pt = rec['w'] * SCALE, rec['h'] * SCALE
    page = doc.new_page(width=w_pt, height=h_pt)
    page.insert_image(page.rect, filename=str(f))
    tw = pymupdf.TextWriter(page.rect)
    foot = []
    for l in rec['lines']:
        text = l['s']
        if not text.strip():
            continue
        box_w = l['w'] * rec['w'] * SCALE
        box_h = l['h'] * rec['h'] * SCALE
        unit = font.text_length(text, fontsize=1) or 1
        fs = min(box_w / unit, box_h * 1.15)
        if fs < 1:
            continue
        x = l['x'] * rec['w'] * SCALE
        top = (1 - l['y'] - l['h']) * rec['h'] * SCALE
        baseline = top + 0.86 * box_h
        tw.append((x, baseline), text, font=font, fontsize=fs)
        if 0.18 < l['y'] < 0.26:
            foot.append(text)
    tw.write_text(page, render_mode=3)
    title = normalize(' '.join(foot))
    if title and title not in RUNNING_HEADERS and title not in seen:
        seen.add(title)
        toc.append([1, title, idx + 1])

doc.set_page_labels([
    {'startpage': 0, 'prefix': '', 'style': 'D', 'firstpagenum': 199},
    {'startpage': len(part_a), 'prefix': '', 'style': 'D', 'firstpagenum': 35},
])
doc.set_toc(toc)
doc.set_metadata({'title': '우리시대의글쓰기 (워터마크 제거, OCR 텍스트 포함)', 'creator': 'clean_pages + Vision OCR'})
doc.save(OUT, garbage=4, deflate=True)
print('saved', OUT.name, OUT.stat().st_size // 1024, 'KB', 'toc', len(toc))
