"""Dev helper: render the app, fill a sample quote, capture screenshot + 32x32 icon."""
import sys, time, tkinter as tk
from PIL import ImageGrab, Image, ImageDraw, ImageFont
sys.path.insert(0, '.')
from rdc_quote_checker.ui import QuoteCheckerApp
from rdc_quote_checker.data import DataStore
root = tk.Tk(); root.geometry("1020x680+40+40")
app = QuoteCheckerApp(root, DataStore())
root.update(); time.sleep(0.5); root.update()
print([n for n in dir(app) if not n.startswith('_')][:40])
# try to add sample lines via public API if present
for name in ('add_sample_lines','_add_line','add_line'):
    if hasattr(app, name): print('has', name)
root.update(); time.sleep(0.5)
x, y = root.winfo_rootx(), root.winfo_rooty(); w, h = root.winfo_width(), root.winfo_height()
img = ImageGrab.grab(bbox=(x-8, y-31, x+w+8, y+h+8)); img.save('assets/screenshot-quote.png'); print('shot', img.size)
root.destroy()
# icon 32x32: blue rounded square with white tooth-ish "RDC" monogram
ic = Image.new('RGBA', (128,128), (0,0,0,0)); d = ImageDraw.Draw(ic)
d.rounded_rectangle((4,4,124,124), radius=28, fill=(30,64,175,255))
try: f = ImageFont.truetype('arialbd.ttf', 52)
except Exception: f = ImageFont.load_default()
d.text((64,66), 'RDC', fill='white', font=f, anchor='mm')
ic.resize((32,32), Image.LANCZOS).save('assets/icon-32.png'); ic.save('assets/icon-128.png'); print('icon ok')
