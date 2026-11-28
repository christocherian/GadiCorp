"""Convert the native renderer's PPM cards (host/out/previews) to PNG + one contact sheet (Pillow)."""
from pathlib import Path
from PIL import Image, ImageDraw

directory = Path(__file__).resolve().parents[1] / 'host/out/previews'
files = sorted(directory.glob('*.ppm'))
if len(files) < 11:
    raise SystemExit('Run the card test first (firmware/host/build.ps1); expected >= 11 native PPM cards')
cols = 4
rows = (len(files) + cols - 1) // cols
sheet = Image.new('RGB', (cols * 400, rows * 268), '#202020')
draw = ImageDraw.Draw(sheet)
for i, path in enumerate(files):
    im = Image.open(path)
    im.save(path.with_suffix('.png'))
    x, y = (i % cols) * 400, (i // cols) * 268
    sheet.paste(im.resize((400, 240)), (x, y + 24))
    draw.text((x + 8, y + 5), path.stem, fill='white')
sheet.save(directory / 'contact.png')
print(directory / 'contact.png', len(files), 'cards')
