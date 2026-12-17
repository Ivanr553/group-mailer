"""Regenerate packaging/groupmailer.ico (needs Pillow; not a project dependency).

    python packaging/make_icon.py packaging/groupmailer.ico [preview.png]
"""
import sys
from PIL import Image, ImageDraw
S = 1024
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle([40, 40, S-40, S-40], radius=200, fill=(15, 108, 189, 255))
# envelope
l, t, r, b = 200, 300, S-200, S-300
w = 36
d.rounded_rectangle([l, t, r, b], radius=40, fill=(255, 255, 255, 255))
d.line([(l+30, t+30), (S//2, (t+b)//2+40), (r-30, t+30)], fill=(15, 108, 189, 255), width=w, joint="curve")
sizes = [(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)]
img.save(sys.argv[1], sizes=sizes)
if len(sys.argv) > 2:
    img.resize((256, 256), Image.LANCZOS).save(sys.argv[2])
