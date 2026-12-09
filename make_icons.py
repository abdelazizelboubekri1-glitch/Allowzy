from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

folder = Path(__file__).resolve().parent / "assets"
folder.mkdir(exist_ok=True)
for n in (180,192,512):
    im = Image.new("RGB",(n,n),"#193e30")
    d = ImageDraw.Draw(im)
    m=round(n*.17)
    d.rounded_rectangle((m,m,n-m,n-m),radius=round(n*.10),outline="#e4bf85",width=max(2,round(n*.017)))
    d.text((n*.5,n*.46),"ALZ",font=ImageFont.load_default(size=round(n*.245)),fill="#e4bf85",anchor="mm")
    d.text((n*.5,n*.65),"Allowzy",font=ImageFont.load_default(size=round(n*.074)),fill="white",anchor="mm")
    im.save(folder / f"icon-{n}.png")
