import os, secrets, hashlib, hmac, time, re, base64, io, threading
from pathlib import Path
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from html import escape
from urllib.parse import parse_qs
from http.cookies import SimpleCookie
from email.parser import BytesParser
from email.policy import default
from contextlib import contextmanager
from PIL import Image, ImageOps, UnidentifiedImageError
import psycopg
from psycopg.rows import dict_row

DATABASE_URL=os.getenv('DATABASE_URL','')
if not DATABASE_URL: raise RuntimeError('Set DATABASE_URL to the private PostgreSQL session-pooler connection string.')
PASSWORD=os.getenv('ADMIN_PASSWORD','')
if len(PASSWORD)<16: raise RuntimeError('Set ADMIN_PASSWORD to at least 16 characters before starting.')
SALT=secrets.token_bytes(16)
PW_HASH=hashlib.pbkdf2_hmac('sha256',PASSWORD.encode(),SALT,310000)
SECURE=os.getenv('COOKIE_SECURE','1')!='0'
Image.MAX_IMAGE_PIXELS=20_000_000
STAGES=[('استلام الطلب','Order received'),('أخذ القياسات','Measurements'),('اعتماد التصميم','Design approved'),('تجهيز المواد','Materials preparation'),('التصنيع','Manufacturing'),('التشطيب','Finishing'),('التركيب','Installation'),('التسليم','Delivered')]
FIELDS=[('title','اسم العمل','Project title'),('customer','اسم الزبون (داخلي)','Customer name (private)'),('phone','هاتف الزبون (داخلي)','Customer phone (private)'),('wood','نوع الخشب','Wood type'),('dimensions','القياسات','Measurements'),('finish','اللون والتشطيب','Color and finish'),('due','موعد التسليم','Expected delivery'),('worker','العامل أو الفريق (داخلي)','Worker or team (private)'),('description','تفاصيل العمل للزبون','Customer-visible description'),('internal','ملاحظات داخلية','Private notes')]
CSS='''*{box-sizing:border-box}body{margin:0;background:#f4f4ed;color:#1c372d;font:16px system-ui,Tahoma,Arial,sans-serif}header{background:#193e30;color:white;padding:18px 5%;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}header a{color:white} .brand{display:flex;align-items:center;gap:12px}.logo{border:1px solid #d3b17d;border-radius:12px;padding:8px 13px;font-size:26px;color:#eac88c}.brand b{font-size:24px}.official-logo{display:block;width:min(320px,82vw);height:auto;border-radius:9px}.brand small{display:block;letter-spacing:2px;color:#c7d8cd}main{max-width:1050px;margin:auto;padding:28px 16px 60px}.narrow{max-width:650px;margin:auto}.panel{background:white;border:1px solid #e0e5dc;border-radius:16px;padding:22px;margin:16px 0;box-shadow:0 5px 16px #193e3007}h1{font-size:clamp(25px,5vw,34px);margin:0 0 10px}h2{font-size:22px;margin:0 0 15px}p{line-height:1.6}.muted{color:#617168;font-size:14px}a{color:#245b43}label{display:block;font-weight:650;margin:12px 0 6px}input,textarea,select{width:100%;padding:12px;border:1px solid #c6d1c7;border-radius:9px;font:inherit;background:#fff;color:#1c372d}textarea{min-height:95px}button,.btn{display:inline-block;background:#285843;color:white;border:0;border-radius:9px;padding:12px 18px;font:inherit;font-weight:700;text-decoration:none;cursor:pointer}.secondary{background:#e7eee8;color:#24543d}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 20px}.row{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}.wide{width:100%;margin-top:16px}.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}.stat{background:#e8eee7;border-radius:10px;padding:14px}.stat strong{font-size:28px;display:block}.err{background:#fce9e4;color:#942f23;padding:12px;border-radius:9px}.ok{background:#e5f1e7;padding:12px;border-radius:9px}.stage{padding:11px 0;border-bottom:1px solid #e5e9e3;display:flex;gap:10px;align-items:center}.done{color:#28704d}.current{font-weight:bold;color:#a66a16}.progress{height:10px;background:#e4ebe4;border-radius:10px;overflow:hidden}.progress span{display:block;height:100%;background:#36825a}.details{display:grid;grid-template-columns:1fr 1fr;gap:12px}.details div{background:#f7f8f5;padding:12px;border-radius:9px;white-space:pre-wrap;overflow-wrap:anywhere}.photos{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px}.photos img{width:100%;height:180px;object-fit:contain;background:#edf1ed;border-radius:10px}.code{font-family:monospace;direction:ltr;overflow-wrap:anywhere;user-select:all;font-size:18px}table{width:100%;border-collapse:collapse}th,td{text-align:start;padding:10px;border-bottom:1px solid #e0e5dc}.scroll{overflow:auto}footer{text-align:center;color:#65756a;font-size:13px;padding:15px}button:focus-visible,input:focus-visible,a:focus-visible{outline:3px solid #c69a60;outline-offset:2px}@media(max-width:600px){.grid,.details{grid-template-columns:1fr}.panel{padding:16px}.stats{grid-template-columns:1fr 1fr}.stat strong{font-size:22px}}'''
class Database:
    def __init__(self, conn):
        self.conn=conn
    def execute(self, sql, args=()):
        return self.conn.execute(sql.replace('?', '%s'), args)

def connect():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row, connect_timeout=12,
        sslmode='verify-full', sslrootcert=os.getenv('DATABASE_CA_FILE','/usr/local/share/ca-certificates/supabase-prod-2021.crt'), prepare_threshold=None)

@contextmanager
def db():
    with connect() as conn:
        conn.execute("SET LOCAL search_path TO allowzy, pg_catalog")
        yield Database(conn)

with connect() as conn:
    conn.execute("CREATE SCHEMA IF NOT EXISTS allowzy")
    conn.execute("REVOKE ALL ON SCHEMA allowzy FROM PUBLIC")
    conn.execute("SET LOCAL search_path TO allowzy, pg_catalog")
    for sql in [
        """CREATE TABLE IF NOT EXISTS jobs(id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,serial TEXT NOT NULL UNIQUE,title TEXT NOT NULL,customer TEXT,phone TEXT,wood TEXT,dimensions TEXT,finish TEXT,due TEXT,worker TEXT,description TEXT,internal TEXT,total BIGINT NOT NULL DEFAULT 0,paid BIGINT NOT NULL DEFAULT 0,cost BIGINT NOT NULL DEFAULT 0,stage INTEGER NOT NULL DEFAULT 0,updated TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS updates(id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,job_id BIGINT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,stage INTEGER NOT NULL,note TEXT NOT NULL,created TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS photos(id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,job_id BIGINT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,caption TEXT NOT NULL,image BYTEA NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,csrf TEXT NOT NULL,expires BIGINT NOT NULL)""",
        "CREATE INDEX IF NOT EXISTS updates_job_idx ON updates(job_id)",
        "CREATE INDEX IF NOT EXISTS photos_job_idx ON photos(job_id)"
    ]:
        conn.execute(sql)
    for table in ('jobs','updates','photos','sessions'):
        conn.execute('ALTER TABLE '+table+' ENABLE ROW LEVEL SECURITY')
    conn.execute('REVOKE ALL ON ALL TABLES IN SCHEMA allowzy FROM PUBLIC')

def e(x): return escape(str(x if x is not None else ''),quote=True)
def now(): return datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
def digest(x): return hashlib.sha256(x.encode()).hexdigest()
def money(x): return f'{x/1000:,.3f} BHD'
def amount(x):
    try:
        d=Decimal(x or '0'); v=d*1000
        if not v.is_finite() or v<0 or v>999999999999 or v!=v.to_integral_value(): raise ValueError()
        return int(v)
    except (InvalidOperation,ValueError): raise ValueError('Invalid amount / مبلغ غير صالح')
def token(): return secrets.token_urlsafe(32)
def serial(): return 'ALZ-'+secrets.token_hex(12).upper()
def cookie(name,value,age): return f'{name}={value}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}'+('; Secure' if SECURE else '')
def getcookies(env):
    c=SimpleCookie()
    try: c.load(env.get('HTTP_COOKIE',''))
    except: pass
    return {k:v.value for k,v in c.items()}
def get_session(cookies):
    raw=cookies.get('alz_session','')
    if not raw or len(raw)>100: return None
    with db() as c: return c.execute('SELECT * FROM sessions WHERE token=? AND expires>?',(digest(raw),int(time.time()))).fetchone()
RATE={}; LOCK=threading.Lock()
def allowed(key,limit,window):
    now_=time.monotonic()
    with LOCK:
        if len(RATE)>5000:
            for k,(n,t) in list(RATE.items()):
                if now_-t>900: RATE.pop(k,None)
            if len(RATE)>5000 and key not in RATE: return False
        n,t=RATE.get(key,(0,now_))
        if now_-t>=window: n,t=0,now_
        RATE[key]=(n+1,t); return n<limit

def response(start,body,status='200 OK',extra=(),ctype='text/html; charset=utf-8'):
    raw=body.encode() if isinstance(body,str) else body
    headers=[('Content-Type',ctype),('Content-Length',str(len(raw))),('Cache-Control','no-store'),('X-Content-Type-Options','nosniff'),('X-Frame-Options','DENY'),('Referrer-Policy','no-referrer'),('Content-Security-Policy',"default-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; manifest-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")]
    if SECURE: headers.append(('Strict-Transport-Security','max-age=31536000'))
    start(status,headers+list(extra)); return [raw]
def redirect(start,path,extra=()): return response(start,'','303 See Other',[('Location',path),*extra])
def formdata(env):
    try: n=int(env.get('CONTENT_LENGTH') or '0')
    except ValueError: raise ValueError('Invalid request')
    if n<0 or n>8_000_000: raise ValueError('Maximum upload 8 MB / حجم الملف الأقصى 8 MB')
    typ=env.get('CONTENT_TYPE',''); raw=env['wsgi.input'].read(n)
    if typ.startswith('application/x-www-form-urlencoded'):
        return {k:v[-1] for k,v in parse_qs(raw.decode('utf-8'),keep_blank_values=True,max_num_fields=50).items()}
    if typ.startswith('multipart/form-data'):
        m=BytesParser(policy=default).parsebytes(b'Content-Type: '+typ.encode()+b'\r\nMIME-Version: 1.0\r\n\r\n'+raw); result={}
        for i,p in enumerate(m.iter_parts()):
            if i>20: raise ValueError('Too many fields')
            key=p.get_param('name',header='content-disposition'); val=p.get_payload(decode=True) or b''
            if key: result[key]=val if p.get_filename() is not None else val.decode('utf-8')
        return result
    raise ValueError('Invalid form')

def page(lang,title,body,admin=False,tracking_code=None):
    ar=lang=='ar'; other='en' if ar else 'ar'; direction='rtl' if ar else 'ltr'
    switch_label='English' if ar else 'العربية'
    switch=(f'<form method="post" action="/track?lang={other}"><input type="hidden" name="serial" value="{e(tracking_code)}"><button class="secondary" type="submit">{switch_label}</button></form>' if tracking_code else f'<a href="?lang={other}">{switch_label}</a>')
    return f'''<!doctype html><html lang="{lang}" dir="{direction}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#193e30"><meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="Allowzy"><link rel="manifest" href="/assets/manifest.webmanifest"><link rel="apple-touch-icon" href="/assets/icon-180.png"><link rel="icon" type="image/png" href="/assets/icon-192.png"><title>{e(title)} | Allowzy</title><style>{CSS}</style></head><body><header><div class="brand"><div><img class="official-logo" src="/assets/allowzy-logo.webp" width="420" height="139" alt="Allowzy Carpentry W.L.L."><small>{'اللوزي · النجارة والديكور' if ar else 'Workshop management &amp; order tracking'}</small></div></div><div class="row"><a href="/?lang={lang}">{'تتبع الطلب' if ar else 'Track order'}</a><a href="/admin?lang={lang}">{'الإدارة' if ar else 'Admin'}</a>{switch}</div></header><main>{body}</main><footer>Allowzy · {'النجارة والديكور' if ar else 'Carpentry & interiors'}</footer></body></html>'''
def tr(lang,a,b): return a if lang=='ar' else b
def hidden(name,value): return f'<input type="hidden" name="{e(name)}" value="{e(value)}">'
def formstart(path,lang,csrf='',multipart=False): return f'<form method="post" action="{path}?lang={lang}"'+(' enctype="multipart/form-data"' if multipart else '')+'>'+ (hidden('csrf',csrf) if csrf else '')
def field(name,label,value='',kind='text',required=False):
    attrs=' required' if required else ''
    if kind=='textarea': inp=f'<textarea name="{name}" maxlength="4000"{attrs}>{e(value)}</textarea>'
    else: inp=f'<input name="{name}" type="{kind}" value="{e(value)}" maxlength="250"{attrs}'+(' min="0" step="0.001"' if kind=='number' else '')+'>'
    return f'<label>{e(label)}{inp}</label>'
def btn(text): return f'<button class="wide" type="submit">{e(text)}</button>'
def tracking(lang,result=None,error=''):
    t=lambda a,b:tr(lang,a,b)
    body=f'<section class="narrow"><div class="panel"><h1>{t("تتبع طلبك", "Track your order")}</h1><p class="muted">{t("أدخل الرقم التسلسلي الذي تسلمته من الورشة.","Enter the tracking number supplied by the workshop.")}</p>'
    if error: body+=f'<p class="err">{e(error)}</p>'
    body+=formstart('/track',lang)+field('serial',t('الرقم التسلسلي','Tracking number'),'',required=True)+btn(t('عرض تفاصيل العمل','View project'))+'</form></div>'
    if not result: body+=f'<details class="panel"><summary>{t("تثبيت التطبيق على هاتفك","Install on your phone")}</summary><p>{t("آيفون: افتح الرابط في Safari، ثم مشاركة، ثم إضافة إلى الشاشة الرئيسية. أندرويد: افتح الرابط في Chrome، ثم القائمة، ثم تثبيت التطبيق أو إضافة إلى الشاشة الرئيسية. يحتاج التطبيق إلى الإنترنت.","iPhone: open in Safari, tap Share, then Add to Home Screen. Android: open in Chrome, open the menu, then Install app or Add to Home screen. Internet required.")}</p></details>'
    if result:
        j=result; st=j['stage']; percent=round(st/(len(STAGES)-1)*100)
        body+=f'<div class="panel"><div class="row"><h2>{e(j["title"])}</h2><span class="current">{e(STAGES[st][lang=="en"])}</span></div><p class="code">{e(j["serial"])}</p><p>{t("تقدم المراحل (تقديري)","Stage progress (estimated)")} · {percent}%</p><div class="progress"><span style="width:{percent}%"></span></div><p class="muted">{t("آخر تحديث","Last updated")}: {e(j["updated"])}</p><div class="details">'
        for key,a,b in FIELDS:
            if key in ('wood','dimensions','finish','due','description'):
                body+=f'<div><small class="muted">{t(a,b)}</small><br>{e(j[key] or "—")}</div>'
        for key,val in [(t('الثمن الإجمالي','Total'),j['total']),(t('المدفوع','Paid'),j['paid']),(t('المتبقي','Balance'),j['total']-j['paid'])]: body+=f'<div><small class="muted">{key}</small><br><b>{money(val)}</b></div>'
        body+='</div></div><div class="panel"><h2>'+t('مراحل العمل','Project stages')+'</h2>'
        for i,s in enumerate(STAGES):
            state='done' if i<st or st==7 else 'current' if i==st else ''; mark='✓' if i<st or st==7 else '◉' if i==st else '○'
            body+=f'<div class="stage {state}">{mark} {e(s[lang=="en"])}</div>'
        body+='</div>'+history(j['id'],lang)+photos(j['id'],lang)
    return page(lang,t('تتبع الطلب','Track order'),body+'</section>',tracking_code=result['serial'] if result else None)
def history(jid,lang):
    with db() as c: rows=c.execute('SELECT stage,note,created FROM updates WHERE job_id=? ORDER BY id DESC',(jid,)).fetchall()
    if not rows: return ''
    return '<div class="panel"><h2>'+tr(lang,'سجل التحديثات','Updates')+'</h2>'+''.join(f'<div class="stage"><div><b>{e(STAGES[r["stage"]][lang=="en"])}</b><p>{e(r["note"])}</p><small class="muted">{e(r["created"])}</small></div></div>' for r in rows)+'</div>'
def photos(jid,lang,csrf=''):
    with db() as c: rows=c.execute('SELECT id,caption,image FROM photos WHERE job_id=? ORDER BY id DESC',(jid,)).fetchall()
    if not rows: return ''
    body='<div class="panel"><h2>'+tr(lang,'صور العمل','Project photos')+'</h2><div class="photos">'
    for r in rows:
        body+=f'<div><img alt="{e(r["caption"])}" src="data:image/jpeg;base64,{base64.b64encode(r["image"]).decode()}"><p>{e(r["caption"])}</p>'
        if csrf: body+=formstart('/photo/delete',lang,csrf)+hidden('id',r['id'])+hidden('job',jid)+btn(tr(lang,'حذف الصورة','Delete photo'))+'</form>'
        body+='</div>'
    return body+'</div></div>'
def login(lang,csrf,error=''):
    t=lambda a,b:tr(lang,a,b)
    return page(lang,t('دخول الإدارة','Admin login'),'<section class="narrow panel"><h1>'+t('دخول الإدارة','Admin login')+'</h1>'+ (f'<p class="err">{e(error)}</p>' if error else '')+formstart('/login',lang,csrf)+field('password',t('كلمة المرور','Password'),kind='password',required=True)+btn(t('دخول','Sign in'))+'</form></section>')
def dashboard(lang,s,q=''):
    t=lambda a,b:tr(lang,a,b)
    with db() as c:
        jobs=c.execute('SELECT * FROM jobs ORDER BY id DESC').fetchall()
    found=[j for j in jobs if not q or q.casefold() in ' '.join(str(j[k] or '') for k in ('title','customer','serial','worker')).casefold()]
    body=f'<div class="row"><h1>{t("إدارة الورشة","Workshop dashboard")}</h1><a class="btn" href="/job/new?lang={lang}">{t("+ مشروع جديد","+ New project")}</a>'+formstart('/logout',lang,s['csrf'])+'<button class="secondary">'+t('خروج','Sign out')+'</button></form></div><div class="stats">'
    for val,label in [(len(jobs),t('كل المشاريع','All projects')),(sum(j['stage']!=7 for j in jobs),t('قيد العمل','In progress')),(sum(j['stage']==7 for j in jobs),t('تم التسليم','Delivered'))]: body+=f'<div class="stat">{label}<strong>{val}</strong></div>'
    body+=f'</div><div class="panel"><form method="get" action="/admin">{hidden("lang",lang)}{field("q",t("بحث عن مشروع أو زبون أو عامل","Search projects, customers or workers"),q)}{btn(t("بحث","Search"))}</form></div><div class="panel scroll"><table><thead><tr>'+''.join(f'<th>{x}</th>' for x in [t('المشروع','Project'),t('الزبون','Customer'),t('الفريق','Team'),t('الحالة','Status'),t('المتبقي','Balance')])+'</tr></thead><tbody>'
    for j in found: body+=f'<tr><td><a href="/job/{j["id"]}?lang={lang}">{e(j["title"])}</a></td><td>{e(j["customer"])}</td><td>{e(j["worker"])}</td><td>{e(STAGES[j["stage"]][lang=="en"])}</td><td>{money(j["total"]-j["paid"])}</td></tr>'
    body+='</tbody></table>'+ (f'<p>{t("لا توجد مشاريع","No projects")}</p>' if not found else '')+'</div>'
    return page(lang,t('الإدارة','Admin'),body)
def jobpage(lang,s,j=None,error=''):
    t=lambda a,b:tr(lang,a,b); v=lambda k,d='':j[k] if j else d; csrf=s['csrf']
    body=f'<a href="/admin?lang={lang}">← {t("العودة للإدارة","Back to dashboard")}</a><div class="panel"><h1>{t("تعديل المشروع","Edit project") if j else t("مشروع جديد","New project")}</h1>'
    if error: body+=f'<p class="err">{e(error)}</p>'
    if j: body+=f'<p>{t("رقم التتبع الخاص بالزبون","Customer tracking number")}</p><p class="code">{e(j["serial"])}</p><p class="muted">{t("أرسل هذا الرقم ورابط التطبيق للزبون فقط.","Share this number and the app URL only with the customer.")}</p>'
    body+=formstart('/job/save',lang,csrf)+hidden('id',v('id'))+'<div class="grid">'
    for key,a,b in FIELDS: body+=field(key,t(a,b),v(key),'textarea' if key in ('description','internal') else 'date' if key=='due' else 'text',key=='title')
    for key,a,b in [('total','الثمن الإجمالي','Total price'),('paid','المدفوع','Paid'),('cost','التكلفة الداخلية','Private cost')]: body+=field(key,t(a,b)+' (BHD)',f'{v(key,0)/1000:.3f}','number')
    body+='</div><label>'+t('مرحلة العمل','Project stage')+'<select name="stage">'+''.join(f'<option value="{i}"'+(' selected' if i==v('stage',0) else '')+'>'+e(st[lang=='en'])+'</option>' for i,st in enumerate(STAGES))+'</select></label>'+field('note',t('تحديث يظهر للزبون','Customer-visible update'),kind='textarea')+btn(t('حفظ المشروع','Save project'))+'</form></div>'
    if j:
        body+=f'<div class="panel"><h2>{t("صور تقدم العمل","Progress photos")}</h2>'+formstart('/photo/add',lang,csrf,True)+hidden('job',j['id'])+f'<label>{t("صورة (حتى 8 MB)","Image (up to 8 MB)")}<input type="file" name="image" accept="image/jpeg,image/png,image/webp" required></label>'+field('caption',t('وصف الصورة للزبون','Customer-visible caption'))+btn(t('رفع الصورة','Upload photo'))+'</form></div>'+photos(j['id'],lang,csrf)+history(j['id'],lang)
    return page(lang,t('المشروع','Project'),body)

def app(env,start):
    path=env.get('PATH_INFO','/'); method=env.get('REQUEST_METHOD','GET'); qs=parse_qs(env.get('QUERY_STRING','')); lang='en' if qs.get('lang',['ar'])[0]=='en' else 'ar'; t=lambda a,b:tr(lang,a,b)
    assets={'/assets/allowzy-logo.webp':'image/webp','/assets/manifest.webmanifest':'application/manifest+json; charset=utf-8', **{f'/assets/icon-{n}.png':'image/png' for n in (180,192,512)}}
    if path in assets and method=='GET':
        return response(start,(Path(__file__).resolve().parent/path.lstrip('/')).read_bytes(),ctype=assets[path])
    if path=='/health' and method=='GET': return response(start,'ok',ctype='text/plain')
    if method not in ('GET','POST'): return response(start,'Method not allowed','405 Method Not Allowed')
    cookies=getcookies(env); s=get_session(cookies); ip=env.get('REMOTE_ADDR','unknown')
    if os.getenv('TRUST_PROXY','0')=='1': ip=env.get('HTTP_X_FORWARDED_FOR','').split(',')[-1].strip() or ip
    try:
        if path=='/' and method=='GET': return response(start,tracking(lang))
        if path=='/track' and method=='POST':
            if not allowed(('track',ip),40,60): return response(start,tracking(lang,error=t('حاول لاحقاً','Try again later')),'429 Too Many Requests')
            f=formdata(env); code=str(f.get('serial','')).strip().upper(); j=None
            if re.fullmatch(r'ALZ-[0-9A-F]{24}',code):
                with db() as c: j=c.execute('SELECT id,serial,title,wood,dimensions,finish,due,description,total,paid,stage,updated FROM jobs WHERE serial=?',(code,)).fetchone()
            return response(start,tracking(lang,j,'' if j else t('الرقم غير موجود، تأكد منه.','Tracking number not found.')))
        if path=='/login' and method=='GET':
            csrf=token(); return response(start,login(lang,csrf),extra=[('Set-Cookie',cookie('alz_login',csrf,900))])
        if path=='/login' and method=='POST':
            f=formdata(env); csrf=str(f.get('csrf',''))
            if not csrf or not hmac.compare_digest(csrf,cookies.get('alz_login','')): return response(start,'Invalid login request','403 Forbidden')
            if not allowed(('login',ip),8,300) or not allowed(('login-global',),80,300): return response(start,login(lang,csrf,t('محاولات كثيرة، حاول لاحقاً','Too many attempts')),'429 Too Many Requests')
            p=str(f.get('password',''))[:1024]
            if not hmac.compare_digest(hashlib.pbkdf2_hmac('sha256',p.encode(),SALT,310000),PW_HASH): return response(start,login(lang,csrf,t('كلمة المرور غير صحيحة','Incorrect password')),'401 Unauthorized')
            raw=token()
            with db() as c:
                c.execute('DELETE FROM sessions WHERE expires<=?',(int(time.time()),)); c.execute('INSERT INTO sessions VALUES(?,?,?)',(digest(raw),token(),int(time.time())+28800))
            return redirect(start,'/admin?lang='+lang,[('Set-Cookie',cookie('alz_session',raw,28800)),('Set-Cookie',cookie('alz_login','',0))])
        if not s: return redirect(start,'/login?lang='+lang) if method=='GET' else response(start,'Unauthorized','401 Unauthorized')
        if method=='POST':
            f=formdata(env); csrf=str(f.get('csrf',''))
            if not hmac.compare_digest(csrf,s['csrf']): return response(start,'Invalid CSRF','403 Forbidden')
            if path=='/logout':
                with db() as c: c.execute('DELETE FROM sessions WHERE token=?',(s['token'],))
                return redirect(start,'/?lang='+lang,[('Set-Cookie',cookie('alz_session','',0))])
            if path=='/job/save':
                jid=str(f.get('id','')); values={key:str(f.get(key,'')).strip()[:4000 if key in ('description','internal') else 250] for key,_,_ in FIELDS}
                if not values['title']: raise ValueError('Project title required / اسم العمل مطلوب')
                values.update({k:amount(str(f.get(k,'0'))) for k in ('total','paid','cost')}); stage=int(f.get('stage','0')); note=str(f.get('note','')).strip()[:4000]
                if not 0<=stage<len(STAGES) or values['paid']>values['total']: raise ValueError('Invalid stage or paid amount / تحقق من المرحلة والمبلغ')
                values.update(stage=stage,updated=now())
                with db() as c:
                    if jid:
                        jid=int(jid)
                        old=c.execute('SELECT stage FROM jobs WHERE id=?',(jid,)).fetchone()
                        if not old: return response(start,'Not found','404 Not Found')
                        c.execute('UPDATE jobs SET '+','.join(k+'=?' for k in values)+' WHERE id=?',(*values.values(),jid))
                    else:
                        old=None; values['serial']=serial(); jid=c.execute('INSERT INTO jobs('+','.join(values)+') VALUES('+','.join('?' for _ in values)+') RETURNING id',tuple(values.values())).fetchone()['id']
                    if old is None or old['stage']!=stage or note: c.execute('INSERT INTO updates(job_id,stage,note,created) VALUES(?,?,?,?)',(jid,stage,note,now()))
                return redirect(start,f'/job/{jid}?lang={lang}')
            if path=='/photo/add':
                jid=int(f.get('job','0')); raw=f.get('image',b'')
                if not isinstance(raw,bytes) or not raw: raise ValueError('Image required')
                try:
                    with Image.open(io.BytesIO(raw)) as im:
                        if im.format not in ('JPEG','PNG','WEBP') or im.width*im.height>20_000_000: raise ValueError('Unsupported image or image too large')
                        im=ImageOps.exif_transpose(im).convert('RGB'); im.thumbnail((1280,1280)); out=io.BytesIO(); im.save(out,'JPEG',quality=76,optimize=True)
                except (UnidentifiedImageError,OSError,Image.DecompressionBombError): raise ValueError('Invalid image / صورة غير صالحة')
                with db() as c:
                    if not c.execute('SELECT id FROM jobs WHERE id=?',(jid,)).fetchone(): return response(start,'Not found','404 Not Found')
                    if c.execute('SELECT count(*) AS n FROM photos WHERE job_id=?',(jid,)).fetchone()['n']>=8: raise ValueError('Maximum 8 photos per project / 8 صور كحد أقصى')
                    c.execute('INSERT INTO photos(job_id,caption,image) VALUES(?,?,?)',(jid,str(f.get('caption',''))[:250],out.getvalue())); c.execute('UPDATE jobs SET updated=? WHERE id=?',(now(),jid))
                return redirect(start,f'/job/{jid}?lang={lang}')
            if path=='/photo/delete':
                jid=int(f.get('job','0'))
                with db() as c: c.execute('DELETE FROM photos WHERE id=? AND job_id=?',(int(f.get('id','0')),jid)); c.execute('UPDATE jobs SET updated=? WHERE id=?',(now(),jid))
                return redirect(start,f'/job/{jid}?lang={lang}')
        if method=='GET':
            if path=='/admin': return response(start,dashboard(lang,s,qs.get('q',[''])[0][:250]))
            if path=='/job/new': return response(start,jobpage(lang,s))
            if re.fullmatch(r'/job/\d+',path):
                with db() as c: j=c.execute('SELECT * FROM jobs WHERE id=?',(int(path.split('/')[-1]),)).fetchone()
                if j: return response(start,jobpage(lang,s,j))
        return response(start,'Not found','404 Not Found')
    except (ValueError,UnicodeError) as ex:
        return response(start,page(lang,'Error',f'<div class="panel"><p class="err">{e(str(ex))}</p><a href="/admin?lang={lang}">{t("العودة للإدارة","Back to dashboard")}</a></div>'),'400 Bad Request')

if __name__=='__main__':
    from wsgiref.simple_server import make_server
    with make_server('127.0.0.1',int(os.getenv('PORT','8080')),app) as server:
        print('Local development only: http://127.0.0.1:'+os.getenv('PORT','8080'),flush=True); server.serve_forever()
