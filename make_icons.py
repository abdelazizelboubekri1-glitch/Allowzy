from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

folder = Path(__file__).resolve().parent / "assets"
with Image.open(folder / "allowzy-logo.webp") as source:
    source=source.convert("RGB")
    w,h=source.size
    wood=source.crop((round(w*.048),round(h*.165),round(w*.565),round(h*.775)))
    for n in (180,192,512):
        im=Image.new("RGB",(n,n),"#f7f1d9")
        d=ImageDraw.Draw(im)
        tile=ImageOps.contain(wood,(round(n*.88),round(n*.64)),Image.Resampling.LANCZOS)
        im.paste(tile,((n-tile.width)//2,round(n*.13)+(round(n*.64)-tile.height)//2))
        d.text((n*.5,n*.83),"Allowzy",font=ImageFont.load_default(size=round(n*.16)),fill="#754b2f",anchor="mm")
        im.save(folder / f"icon-{n}.png")
