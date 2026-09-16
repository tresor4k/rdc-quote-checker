import sys, time, ctypes, tkinter as tk
ctypes.windll.shcore.SetProcessDpiAwareness(2)
from PIL import ImageGrab
sys.path.insert(0, '.')
from rdc_quote_checker.ui import QuoteCheckerApp
from rdc_quote_checker.data import DataStore
root = tk.Tk(); root.geometry("1180x740+300+120")
app = QuoteCheckerApp(root, DataStore()); root.update()
print('proc sample', list(app.procedure_labels.items())[:2] if hasattr(app.procedure_labels,'items') else app.procedure_labels[:2])
print('state sample', list(app.state_labels.items())[:2] if hasattr(app.state_labels,'items') else app.state_labels[:2])
def pick(labels, key):
    for k,v in labels.items():
        if v==key: return k
    return key
for proc,st,price in [('dental-implant','TX','4200'),('dental-crown','TX','1500'),('root-canal','CA','1100'),('dentures','NY','2000'),('tooth-extraction','TX','450')]:
    app.proc_var.set(pick(app.procedure_labels, proc)); app.state_var.set(pick(app.state_labels, st)); app.qty_var.set('1'); app.price_var.set(price)
    try: app.add_line()
    except Exception as e: print('add_line err', proc, e)
root.attributes('-topmost', True); root.lift(); root.focus_force(); root.update(); time.sleep(1.5); root.update()
x, y = root.winfo_rootx(), root.winfo_rooty(); w, h = root.winfo_width(), root.winfo_height()
ImageGrab.grab(bbox=(x-1, y-32, x+w+1, y+h+1)).save('assets/screenshot-quote.png'); print('totals:', app.totals_var.get()[:200]); root.destroy()
