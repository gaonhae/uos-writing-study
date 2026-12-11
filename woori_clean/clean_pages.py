import sys
from pathlib import Path
from PIL import Image, ImageFilter
import numpy as np

def clean(path, out):
    a = np.asarray(Image.open(path).convert('RGB')).astype(np.int16)
    g = a.mean(axis=2)
    sat = a.max(axis=2) - a.min(axis=2)
    candidate = (sat <= 12) & (g >= 237) & (g <= 253)
    dark = (g < 200).astype(np.uint8) * 255
    near_ink = np.asarray(Image.fromarray(dark).filter(ImageFilter.MaxFilter(3))) > 0
    mask = candidate & ~near_ink
    a[mask] = 255
    Image.fromarray(a.astype(np.uint8)).save(out, optimize=True)
    return int(mask.sum())

src = Path(sys.argv[1])
dst = Path(sys.argv[2])
dst.mkdir(parents=True, exist_ok=True)
files = sorted(src.glob('*.png'))
for i, f in enumerate(files, 1):
    n = clean(f, dst / f.name)
    print(f'{i}/{len(files)} {f.name} removed={n}', flush=True)
