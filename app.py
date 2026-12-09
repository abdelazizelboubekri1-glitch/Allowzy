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
CSS+='''
.hero{background:linear-gradient(130deg,#193e30,#315c47);color:#fff;padding:clamp(24px,6vw,52px);border-radius:20px;margin:0 0 22px}.hero h1{font-size:clamp(28px,6vw,48px);line-height:1.3}.hero p{max-width:650px;color:#f0eee6}.hero .eyebrow{color:#eac88c;font-size:14px;letter-spacing:.06em;font-weight:700}.hero .btn{background:#e6c28e;color:#193e30}.hero .secondary{background:transparent;color:white;border:1px solid #adc2b2}.service-grid,.portfolio-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,230px),1fr));gap:16px}.service-tile{padding:18px;background:#f5f6f1;border-radius:12px;border:1px solid #e0e5dc}.service-tile h3{margin:0 0 8px}.portfolio-card{overflow:hidden;border-radius:14px;background:white;border:1px solid #e0e5dc}.portfolio-card img{width:100%;aspect-ratio:4/3;object-fit:cover;display:block;background:#e7eee8}.portfolio-copy{padding:14px;overflow-wrap:anywhere}.portfolio-copy h3{margin:0 0 8px}.portfolio-copy p,.profile-text{white-space:pre-wrap;overflow-wrap:anywhere}.portfolio-copy p{margin:0 0 8px}.empty-gallery{border:1px dashed #afc0b2;padding:24px;border-radius:12px;color:#617168}.nav-link{white-space:nowrap}header nav{display:flex;gap:14px;flex-wrap:wrap;align-items:center}header .brand a{text-decoration:none}.portfolio-admin{margin:12px 0}.portfolio-admin button{background:#8f392e}.hero .row{justify-content:flex-start;gap:12px}.contact-text{white-space:pre-wrap;overflow-wrap:anywhere}
'''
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
        """CREATE TABLE IF NOT EXISTS portfolio(id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,title_ar TEXT NOT NULL,title_en TEXT NOT NULL DEFAULT '',description_ar TEXT NOT NULL DEFAULT '',description_en TEXT NOT NULL DEFAULT '',image BYTEA NOT NULL,created TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS company_profile(id INTEGER PRIMARY KEY CHECK (id=1),about_ar TEXT NOT NULL,about_en TEXT NOT NULL,contact TEXT NOT NULL DEFAULT '')""",
        """CREATE TABLE IF NOT EXISTS workers(id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,username TEXT NOT NULL UNIQUE,display_name TEXT NOT NULL,salt TEXT NOT NULL,password_hash TEXT NOT NULL,active BOOLEAN NOT NULL DEFAULT true)""",
        """CREATE TABLE IF NOT EXISTS worker_sessions(token TEXT PRIMARY KEY,worker_id BIGINT NOT NULL REFERENCES workers(id) ON DELETE CASCADE,csrf TEXT NOT NULL,expires BIGINT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS worker_tasks(id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,worker_id BIGINT NOT NULL REFERENCES workers(id),title TEXT NOT NULL,instructions TEXT NOT NULL DEFAULT '',work_date DATE NOT NULL,start_time TEXT NOT NULL DEFAULT '',end_time TEXT NOT NULL DEFAULT '',status INTEGER NOT NULL DEFAULT 0 CHECK(status BETWEEN 0 AND 3),progress_note TEXT NOT NULL DEFAULT '',updated TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS worker_photos(id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,task_id BIGINT NOT NULL REFERENCES worker_tasks(id) ON DELETE CASCADE,caption TEXT NOT NULL,image BYTEA NOT NULL,created TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS worker_alerts(id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,worker_id BIGINT NOT NULL REFERENCES workers(id) ON DELETE CASCADE,task_id BIGINT REFERENCES worker_tasks(id) ON DELETE SET NULL,kind TEXT NOT NULL,body TEXT NOT NULL DEFAULT '',created TEXT NOT NULL,seen BOOLEAN NOT NULL DEFAULT false)""",
        "ALTER TABLE worker_tasks ADD COLUMN IF NOT EXISTS required_workers INTEGER NOT NULL DEFAULT 0 CHECK(required_workers BETWEEN 0 AND 100)",
        """CREATE TABLE IF NOT EXISTS worker_task_members(task_id BIGINT NOT NULL REFERENCES worker_tasks(id) ON DELETE CASCADE,worker_id BIGINT NOT NULL REFERENCES workers(id),PRIMARY KEY(task_id,worker_id))""",
        """CREATE TABLE IF NOT EXISTS worker_attendance(id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,worker_id BIGINT NOT NULL REFERENCES workers(id),project_name TEXT NOT NULL,work_date DATE NOT NULL,clock_in TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,clock_out TIMESTAMPTZ,note TEXT NOT NULL DEFAULT '',CHECK(clock_out IS NULL OR clock_out>=clock_in))""",
        "ALTER TABLE worker_tasks ADD COLUMN IF NOT EXISTS project_id BIGINT REFERENCES jobs(id)",
        "ALTER TABLE worker_attendance ADD COLUMN IF NOT EXISTS project_id BIGINT REFERENCES jobs(id)",
        "CREATE INDEX IF NOT EXISTS worker_tasks_project_idx ON worker_tasks(project_id)",
        "CREATE INDEX IF NOT EXISTS worker_attendance_project_idx ON worker_attendance(project_id,work_date)",
        "CREATE UNIQUE INDEX IF NOT EXISTS worker_attendance_one_open ON worker_attendance(worker_id) WHERE clock_out IS NULL",
        "CREATE INDEX IF NOT EXISTS worker_attendance_date_idx ON worker_attendance(work_date,worker_id,clock_in)",
        "CREATE INDEX IF NOT EXISTS worker_task_members_worker_idx ON worker_task_members(worker_id,task_id)",
        "CREATE INDEX IF NOT EXISTS worker_tasks_owner_idx ON worker_tasks(worker_id,work_date)",
        "CREATE INDEX IF NOT EXISTS worker_photos_task_idx ON worker_photos(task_id)",
        "CREATE INDEX IF NOT EXISTS worker_alerts_owner_idx ON worker_alerts(worker_id,seen,id)",
        "CREATE INDEX IF NOT EXISTS updates_job_idx ON updates(job_id)",
        "CREATE INDEX IF NOT EXISTS photos_job_idx ON photos(job_id)"
    ]:
        conn.execute(sql)
    for table in ('jobs','updates','photos','sessions','portfolio','company_profile','workers','worker_sessions','worker_tasks','worker_photos','worker_alerts','worker_task_members','worker_attendance'):
        conn.execute('ALTER TABLE '+table+' ENABLE ROW LEVEL SECURITY')
    conn.execute('REVOKE ALL ON ALL TABLES IN SCHEMA allowzy FROM PUBLIC, anon, authenticated')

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
        return {k:v[-1] for k,v in parse_qs(raw.decode('utf-8'),keep_blank_values=True,max_num_fields=150).items()}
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
    return f'''<!doctype html><html lang="{lang}" dir="{direction}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#193e30"><meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="Allowzy"><link rel="manifest" href="/assets/manifest.webmanifest"><link rel="apple-touch-icon" href="/assets/icon-180.png"><link rel="icon" type="image/png" href="/assets/icon-192.png"><title>{e(title)} | Allowzy</title><style>{CSS}</style></head><body><header><div class="brand"><div><img class="official-logo" src="/assets/allowzy-logo.webp" width="420" height="139" alt="Allowzy Carpentry W.L.L."><small>{'اللوزي · النجارة والديكور' if ar else 'Workshop management &amp; order tracking'}</small></div></div><nav aria-label="Navigation"><a class="nav-link" href="/?lang={lang}">{'الرئيسية' if ar else 'Home'}</a><a class="nav-link" href="/portfolio?lang={lang}">{'أعمالنا' if ar else 'Our work'}</a><a class="nav-link" href="/about?lang={lang}">{'عن الشركة' if ar else 'About us'}</a><a class="nav-link" href="/track?lang={lang}">{'تتبع الطلب' if ar else 'Track order'}</a><a class="nav-link" href="/workers?lang={lang}">{'العمال' if ar else 'Workers'}</a><a class="nav-link" href="/admin?lang={lang}">{'الإدارة' if ar else 'Admin'}</a>{switch}</nav></header><main>{body}</main><footer>Allowzy · {'النجارة والديكور' if ar else 'Carpentry & interiors'}</footer></body></html>'''
def tr(lang,a,b): return a if lang=='ar' else b
def hidden(name,value): return f'<input type="hidden" name="{e(name)}" value="{e(value)}">'
def formstart(path,lang,csrf='',multipart=False): return f'<form method="post" action="{path}?lang={lang}"'+(' enctype="multipart/form-data"' if multipart else '')+'>'+ (hidden('csrf',csrf) if csrf else '')
def field(name,label,value='',kind='text',required=False):
    attrs=' required' if required else ''
    if kind=='textarea': inp=f'<textarea name="{name}" maxlength="4000"{attrs}>{e(value)}</textarea>'
    else: inp=f'<input name="{name}" type="{kind}" value="{e(value)}" maxlength="250"{attrs}'+(' min="0" step="0.001"' if kind=='number' else '')+'>'
    return f'<label>{e(label)}{inp}</label>'
def btn(text): return f'<button class="wide" type="submit">{e(text)}</button>'
DEFAULT_ABOUT_AR='شركة Allowzy Carpentry W.L.L. (اللوزي) متخصصة في أعمال النجارة الخشبية وتنفيذ المطابخ والأعمال الخشبية حسب الطلب. نعمل على المشاريع من القياسات والتصميم إلى التصنيع والتشطيب والتركيب، ونوفر لعملائنا إمكانية متابعة مراحل الطلب عبر التطبيق.'
DEFAULT_ABOUT_EN='Allowzy Carpentry W.L.L. specializes in carpentry, custom kitchens and bespoke woodworking. Our work covers measurement, design, manufacturing, finishing and installation. Customers can follow the progress of their orders through our app.'
def company_profile():
    with db() as c:
        p=c.execute('SELECT about_ar,about_en,contact FROM company_profile WHERE id=1').fetchone()
    return p or {'about_ar':DEFAULT_ABOUT_AR,'about_en':DEFAULT_ABOUT_EN,'contact':''}
def service_tiles(lang):
    t=lambda a,b:tr(lang,a,b)
    entries=[(t('مطابخ حسب الطلب','Custom kitchens'),t('تصميم وتنفيذ المطابخ الخشبية حسب المساحة والاحتياجات.','Kitchen woodwork designed around your space and needs.')),(t('أعمال النجارة','Carpentry'),t('تنفيذ الأعمال الخشبية وفق القياسات والتصميم المتفق عليه.','Woodwork made to agreed measurements and designs.')),(t('التشطيب والتركيب','Finishing & installation'),t('تجهيز وتشطيب وتركيب الأعمال الخشبية.','Preparation, finishing and installation of woodwork.'))]
    return '<div class="service-grid">'+''.join(f'<article class="service-tile"><h3>{e(a)}</h3><p>{e(b)}</p></article>' for a,b in entries)+'</div>'
def profile_section(lang,p):
    t=lambda a,b:tr(lang,a,b)
    body=f'<section class="panel"><h2>{t("نبذة عن الشركة","Company profile")}</h2><p><b>Allowzy Carpentry W.L.L.</b></p><p class="profile-text">{e(p["about_ar"] if lang=="ar" else p["about_en"])}</p>'
    if p['contact']: body+=f'<h3>{t("تواصل معنا","Contact us")}</h3><p class="contact-text">{e(p["contact"])}</p>'
    return body+'</section>'
def portfolio_items(lang,limit=12,offset=0,csrf=''):
    t=lambda a,b:tr(lang,a,b)
    with db() as c: rows=c.execute('SELECT id,title_ar,title_en,description_ar,description_en FROM portfolio ORDER BY id DESC LIMIT ? OFFSET ?',(limit+1,offset)).fetchall()
    if not rows: return '<div class="empty-gallery">'+t('لم تُنشر أعمال في المعرض بعد.','No projects have been published in the gallery yet.')+'</div>',False
    more=len(rows)>limit
    body='<div class="portfolio-grid">'
    for r in rows[:limit]:
        title=r['title_ar'] if lang=='ar' else (r['title_en'] or r['title_ar'])
        desc=r['description_ar'] if lang=='ar' else (r['description_en'] or r['description_ar'])
        body+=f'<article class="portfolio-card"><a href="/portfolio/image/{r["id"]}"><img src="/portfolio/image/{r["id"]}" alt="{e(title)}" loading="lazy"></a><div class="portfolio-copy"><h3>{e(title)}</h3><p>{e(desc)}</p>'
        if csrf: body+=formstart('/portfolio/delete',lang,csrf)+hidden('id',r['id'])+f'<div class="portfolio-admin">{btn(t("إزالة من المعرض العام","Remove from public gallery"))}</div></form>'
        body+='</div></article>'
    return body+'</div>',more
def home(lang):
    t=lambda a,b:tr(lang,a,b)
    gallery,_=portfolio_items(lang,6)
    body=f'<section class="hero"><p class="eyebrow">ALLOWZY CARPENTRY W.L.L.</p><h1>{t("اللوزي للنجارة والأعمال الخشبية","Crafted woodwork, made for your space")}</h1><p>{t("مطابخ وأعمال خشبية حسب الطلب. تعرف على شركتنا، شاهد أعمالنا المنجزة أو تابع مراحل طلبك.","Custom kitchens and woodworking. Get to know our company, explore completed projects or track your order.")}</p><div class="row"><a class="btn" href="/portfolio?lang={lang}">{t("شاهد أعمالنا","Explore our work")}</a><a class="btn secondary" href="/track?lang={lang}">{t("تتبع طلبك","Track your order")}</a></div></section>'
    body+=profile_section(lang,company_profile())
    body+=f'<section class="panel"><h2>{t("خدماتنا","Our services")}</h2>{service_tiles(lang)}</section><section class="panel"><div class="row"><h2>{t("أعمالنا المنجزة","Completed projects")}</h2><a href="/portfolio?lang={lang}">{t("عرض المعرض","View gallery")}</a></div>{gallery}</section>'
    return page(lang,t('الرئيسية','Home'),body)
def about_page(lang):
    return page(lang,tr(lang,'عن الشركة','About us'),profile_section(lang,company_profile())+'<section class="panel"><h2>'+tr(lang,'خدماتنا','Our services')+'</h2>'+service_tiles(lang)+'</section>')
def gallery_page(lang,n=0,session=None):
    t=lambda a,b:tr(lang,a,b)
    route='/admin/portfolio' if session else '/portfolio'
    body=f'<h1>{t("معرض الأعمال المنجزة","Completed projects gallery")}</h1>'
    csrf=session['csrf'] if session else ''
    if session:
        p=company_profile()
        body+=f'<p><a href="/admin?lang={lang}">{t("العودة للإدارة","Back to dashboard")}</a></p><section class="panel"><h2>{t("تعديل الملف التعريفي","Edit company profile")}</h2>'+formstart('/company/save',lang,csrf)+field('about_ar','النبذة بالعربية',p['about_ar'],'textarea',True)+field('about_en','Company profile in English',p['about_en'],'textarea',True)+field('contact',t('معلومات التواصل العامة (اختياري)','Public contact details (optional)'),p['contact'],'textarea')+btn(t('حفظ الملف التعريفي','Save company profile'))+'</form></section>'
        body+=f'<section class="panel"><h2>{t("نشر عمل منجز","Publish completed work")}</h2><p class="muted">{t("الصورة والعنوان والوصف ستظهر للجميع. انشر صوراً لديك إذن بنشرها، ولا تدرج أسماء الزبائن أو تفاصيلهم الخاصة.","The photo, title and description will be public. Only upload photos you have permission to publish and omit private customer details.")}</p>'+formstart('/portfolio/add',lang,csrf,True)+field('title_ar','عنوان العمل بالعربية',required=True)+field('title_en','Project title in English')+field('description_ar','وصف العمل بالعربية',kind='textarea')+field('description_en','Project description in English',kind='textarea')+f'<label>{t("صورة العمل","Project photo")}<input type="file" name="image" accept="image/jpeg,image/png,image/webp" required></label><label><input style="width:auto" type="checkbox" name="public_confirm" value="yes" required> {t("لدي إذن بنشر هذه الصورة للعامة","I have permission to publish this photo publicly")}</label>'+btn(t('نشر في المعرض','Publish to gallery'))+'</form></section>'
    cards,more=portfolio_items(lang,12,n*12,csrf)
    body+=cards+'<div class="row" style="margin-top:18px">'
    if n>0: body+=f'<a class="btn secondary" href="{route}?lang={lang}&amp;p={n-1}">{t("السابق","Previous")}</a>'
    if more: body+=f'<a class="btn secondary" href="{route}?lang={lang}&amp;p={n+1}">{t("التالي","Next")}</a>'
    return page(lang,t('أعمالنا','Our work'),body+'</div>')
def portfolio_image(raw):
    if not isinstance(raw,bytes) or not raw: raise ValueError('Image required / الصورة مطلوبة')
    try:
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in ('JPEG','PNG','WEBP') or im.width*im.height>20_000_000: raise ValueError('Unsupported image or image too large')
            im=ImageOps.exif_transpose(im).convert('RGB'); im.thumbnail((1200,1200))
            out=io.BytesIO(); im.save(out,'JPEG',quality=75,optimize=True)
            return out.getvalue()
    except (UnidentifiedImageError,OSError,Image.DecompressionBombError): raise ValueError('Invalid image / صورة غير صالحة')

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
def project_code(project_id):
    return f'PRJ-{int(project_id):06d}' if project_id else ''
def project_select(lang,projects,selected=None,fieldname='project_id',all_option=False):
    t=lambda a,b:tr(lang,a,b)
    first=t('كل المشاريع','All projects') if all_option else t('اختر المشروع','Select project')
    body=f'<label>{t("المشروع ورقمه التسلسلي","Project and serial number")}<select name="{fieldname}"{"" if all_option else " required"}><option value="">{first}</option>'
    for p in projects:
        pid=p['id']; title=p['title']
        body+=f'<option value="{pid}"{" selected" if pid==selected else ""}>{e(project_code(pid)+" · "+title)}</option>'
    return body+'</select></label>'
def project_label(lang,pid,title=''):
    if not pid: return tr(lang,'سجل سابق غير مربوط بمشروع','Legacy record — not linked to a project')
    return project_code(pid)+(' · '+str(title) if title else '')
CSS+='''
.project-actions{display:flex;gap:6px;flex-wrap:wrap;min-width:120px}.project-actions a{display:inline-block;padding:7px 10px;border-radius:8px;font-size:13px;text-decoration:none;font-weight:700;white-space:nowrap}.project-edit{background:#e1ebdf;color:#193e30!important}.project-delete{background:#fbe4df;color:#98392e!important}.delete-confirm{border-top:4px solid #98392e}.delete-confirm button.danger{background:#98392e;color:white}.delete-confirm label.confirm-check{display:flex;gap:9px;align-items:flex-start}.delete-confirm label.confirm-check input{width:auto;margin-top:5px}
'''
def project_actions(lang,jid):
    t=lambda a,b:tr(lang,a,b)
    return f'<div class="project-actions"><a class="project-edit" href="/job/{jid}?lang={lang}">{t("تعديل","Edit")}</a><a class="project-delete" href="/job/{jid}/delete?lang={lang}">{t("حذف","Delete")}</a></div>'
def project_dependencies(c,jid):
    return c.execute('SELECT (SELECT count(*) FROM worker_tasks WHERE project_id=?) AS tasks,(SELECT count(*) FROM worker_attendance WHERE project_id=?) AS attendance',(jid,jid)).fetchone()
def project_delete_page(lang,s,j,deps):
    t=lambda a,b:tr(lang,a,b)
    body=f'<section class="panel narrow delete-confirm"><h1>{t("حذف المشروع","Delete project")}</h1><p><b>{e(j["title"])}</b><br><span class="code">{e(project_code(j["id"]))}</span></p>'
    if deps['tasks'] or deps['attendance']:
        body+=f'<p class="err">{t("لا يمكن حذف هذا المشروع لأنه مرتبط بمهام العمال أو سجلات الحضور. الحذف ممنوع لحماية سجل العمل والساعات.","This project cannot be deleted because it is linked to worker tasks or attendance. Deletion is blocked to protect work history and hours.")}</p><p>{t("مهام مرتبطة","Linked tasks")}: {deps["tasks"]} · {t("سجلات حضور مرتبطة","Linked attendance entries")}: {deps["attendance"]}</p>'
    else:
        body+=f'<p>{t("سيتم حذف المشروع نهائياً مع صوره وتحديثاته وبياناته المالية، ولن يعمل رقم التتبع الخاص به. لا يمكن التراجع عن الحذف.","This permanently deletes the project, its photos, updates and financial details. Its customer tracking number will stop working. This cannot be undone.")}</p>'+formstart('/job/delete',lang,s['csrf'])+hidden('id',j['id'])+f'<label class="confirm-check"><input type="checkbox" name="confirm" value="yes" required> {t("أؤكد حذف هذا المشروع نهائياً","I confirm permanent deletion of this project")}</label><button type="submit" class="wide danger">{t("تأكيد الحذف","Confirm deletion")}</button></form>'
    body+=f'<p><a class="btn secondary" href="/admin?lang={lang}">{t("إلغاء والعودة للقائمة","Cancel and return to list")}</a></p></section>'
    return page(lang,t('حذف المشروع','Delete project'),body)
def dashboard(lang,s,q=''):
    t=lambda a,b:tr(lang,a,b)
    with db() as c:
        jobs=c.execute('SELECT * FROM jobs ORDER BY id DESC').fetchall()
    found=[j for j in jobs if not q or q.casefold() in (' '.join(str(j[k] or '') for k in ('title','customer','serial','worker'))+' '+project_code(j['id'])).casefold()]
    body=f'<div class="row"><h1>{t("إدارة الورشة","Workshop dashboard")}</h1><a class="btn" href="/job/new?lang={lang}">{t("+ مشروع جديد","+ New project")}</a>'+formstart('/logout',lang,s['csrf'])+'<button class="secondary">'+t('خروج','Sign out')+'</button></form></div><div class="stats">'
    for val,label in [(len(jobs),t('كل المشاريع','All projects')),(sum(j['stage']!=7 for j in jobs),t('قيد العمل','In progress')),(sum(j['stage']==7 for j in jobs),t('تم التسليم','Delivered'))]: body+=f'<div class="stat">{label}<strong>{val}</strong></div>'
    body+=f'</div><div class="panel"><div class="row"><div><h2>{t("العمال وجدول العمل","Workers & work schedule")}</h2><p class="muted">{t("إدارة حسابات العمال والمهام والصور والتنبيهات.","Manage worker accounts, schedules, photos and notifications.")}</p></div><a class="btn" href="/admin/workers?lang={lang}">{t("إدارة العمال","Manage workers")}</a></div></div><div class="panel"><div class="row"><div><h2>{t("واجهة الشركة ومعرض الأعمال","Company profile & public gallery")}</h2><p class="muted">{t("تعديل الملف التعريفي ونشر صور الأعمال المنجزة.","Edit the company profile and publish completed work.")}</p></div><a class="btn" href="/admin/portfolio?lang={lang}">{t("إدارة المعرض","Manage gallery")}</a></div></div><div class="panel"><form method="get" action="/admin">{hidden("lang",lang)}{field("q",t("بحث عن مشروع أو زبون أو عامل","Search projects, customers or workers"),q)}{btn(t("بحث","Search"))}</form></div><div class="panel scroll"><table><thead><tr>'+''.join(f'<th>{x}</th>' for x in [t('المشروع','Project'),t('الزبون','Customer'),t('الفريق','Team'),t('الحالة','Status'),t('المتبقي','Balance'),t('الإجراءات','Actions')])+'</tr></thead><tbody>'
    for j in found: body+=f'<tr><td><a href="/job/{j["id"]}?lang={lang}">{e(j["title"])}</a><br><small class="muted">{e(project_code(j['id']))}</small></td><td>{e(j["customer"])}</td><td>{e(j["worker"])}</td><td>{e(STAGES[j["stage"]][lang=="en"])}</td><td>{money(j["total"]-j["paid"])}</td><td>{project_actions(lang,j["id"])}</td></tr>'
    body+='</tbody></table>'+ (f'<p>{t("لا توجد مشاريع","No projects")}</p>' if not found else '')+'</div>'
    return page(lang,t('الإدارة','Admin'),body)
def jobpage(lang,s,j=None,error=''):
    t=lambda a,b:tr(lang,a,b); v=lambda k,d='':j[k] if j else d; csrf=s['csrf']
    body=f'<a href="/admin?lang={lang}">← {t("العودة للإدارة","Back to dashboard")}</a><div class="panel"><h1>{t("تعديل المشروع","Edit project") if j else t("مشروع جديد","New project")}</h1>'
    if error: body+=f'<p class="err">{e(error)}</p>'
    if j: body+=project_actions(lang,j['id'])
    if j: body+=f'<p>{t("الرقم التسلسلي الداخلي للمشروع","Internal project serial number")}</p><p class="code">{e(project_code(j["id"]))}</p><p>{t("رقم التتبع الخاص بالزبون","Customer tracking number")}</p><p class="code">{e(j["serial"])}</p><p class="muted">{t("أرسل هذا الرقم ورابط التطبيق للزبون فقط.","Share this number and the app URL only with the customer.")}</p>'
    body+=formstart('/job/save',lang,csrf)+hidden('id',v('id'))+'<div class="grid">'
    for key,a,b in FIELDS: body+=field(key,t(a,b),v(key),'textarea' if key in ('description','internal') else 'date' if key=='due' else 'text',key=='title')
    for key,a,b in [('total','الثمن الإجمالي','Total price'),('paid','المدفوع','Paid'),('cost','التكلفة الداخلية','Private cost')]: body+=field(key,t(a,b)+' (BHD)',f'{v(key,0)/1000:.3f}','number')
    body+='</div><label>'+t('مرحلة العمل','Project stage')+'<select name="stage">'+''.join(f'<option value="{i}"'+(' selected' if i==v('stage',0) else '')+'>'+e(st[lang=='en'])+'</option>' for i,st in enumerate(STAGES))+'</select></label>'+field('note',t('تحديث يظهر للزبون','Customer-visible update'),kind='textarea')+btn(t('حفظ المشروع','Save project'))+'</form></div>'
    if j:
        body+=f'<div class="panel"><h2>{t("صور تقدم العمل","Progress photos")}</h2>'+formstart('/photo/add',lang,csrf,True)+hidden('job',j['id'])+f'<label>{t("صورة (حتى 8 MB)","Image (up to 8 MB)")}<input type="file" name="image" accept="image/jpeg,image/png,image/webp" required></label>'+field('caption',t('وصف الصورة للزبون','Customer-visible caption'))+btn(t('رفع الصورة','Upload photo'))+'</form></div>'+photos(j['id'],lang,csrf)+history(j['id'],lang)
    return page(lang,t('المشروع','Project'),body)

# Worker accounts, private scheduling and in-app notifications.
WORK_STATUS=[('لم يبدأ','Not started'),('قيد التنفيذ','In progress'),('متوقف / يحتاج تدخلاً','Blocked / needs help'),('مكتمل','Completed')]
CSS+='''
.worker-status{display:inline-block;padding:5px 10px;border-radius:8px;background:#e9eee7;font-size:14px;font-weight:700}.ws1{background:#fff0c9;color:#765311}.ws2{background:#fbe4df;color:#98392e}.ws3{background:#dcefe0;color:#246544}.worker-alert{padding:12px 14px;border-inline-start:4px solid #c89c55;background:#faf6ec;margin:8px 0;border-radius:8px;overflow-wrap:anywhere}.worker-alert.read{background:#f5f6f1;border-color:#c7d1c8}.worker-photo img{aspect-ratio:4/3;object-fit:cover;width:100%;border-radius:10px}.worker-note{white-space:pre-wrap;overflow-wrap:anywhere}.worker-login input[autocomplete]{direction:ltr}.work-card{border-bottom:1px solid #e0e5dc;padding:14px 0;overflow-wrap:anywhere}.work-card:last-child{border:0}.work-card h3{margin:0 0 8px}.work-date{font-variant-numeric:tabular-nums;direction:ltr;unicode-bidi:isolate}.small-button{padding:8px 12px}.worker-list summary{cursor:pointer;font-weight:650}.worker-list details{margin:10px 0;padding:12px;border:1px solid #e0e5dc;border-radius:9px}.notice-count{font-weight:700;color:#9b5b14}
'''
def worker_hash(password,salt):
    return hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),310000).hex()
def worker_password(password):
    if len(password)<12 or len(password)>128: raise ValueError('Password: 12–128 characters / كلمة المرور من 12 إلى 128 حرفاً')
    salt=secrets.token_hex(16)
    return salt,worker_hash(password,salt)
def worker_get_session(cookies):
    raw=cookies.get('alz_worker','')
    if not raw or len(raw)>100: return None
    with db() as c: return c.execute('SELECT s.token,s.csrf,s.worker_id,w.display_name,w.username FROM worker_sessions s JOIN workers w ON w.id=s.worker_id WHERE s.token=? AND s.expires>? AND w.active=true',(digest(raw),int(time.time()))).fetchone()
def worker_today(): return datetime.fromtimestamp(time.time()+10800,timezone.utc).date().isoformat()
def worker_login_page(lang,csrf,error=''):
    t=lambda a,b:tr(lang,a,b)
    body=f'<section class="narrow panel worker-login"><h1>{t("دخول العمال","Worker sign in")}</h1><p class="muted">{t("استعمل اسم المستخدم وكلمة المرور من إدارة الورشة.","Use the username and password provided by the workshop manager.")}</p>'
    if error: body+=f'<p class="err">{e(error)}</p>'
    body+=formstart('/workers/login',lang,csrf)+f'<label>{t("اسم المستخدم","Username")}<input name="username" maxlength="40" autocomplete="username" autocapitalize="none" required></label><label>{t("كلمة المرور","Password")}<input name="password" type="password" maxlength="128" autocomplete="current-password" required></label>'+btn(t('دخول','Sign in'))+'</form></section>'
    return page(lang,t('دخول العمال','Worker login'),body)
def worker_notice(c,wid,tid,kind,body=''):
    c.execute('INSERT INTO worker_alerts(worker_id,task_id,kind,body,created) VALUES(?,?,?,?,?)',(wid,tid,kind,body[:1000],now()))
def task_status(lang,status):
    return f'<span class="worker-status ws{status}">{e(WORK_STATUS[status][lang=="en"])}</span>'
TEAM_FIELDS="(SELECT title FROM jobs WHERE id=t.project_id) AS project_title,(SELECT display_name FROM workers WHERE id=t.worker_id) AS supervisor_name,(SELECT count(*) FROM worker_task_members m JOIN workers w ON w.id=m.worker_id AND w.active=true WHERE m.task_id=t.id) AS assigned_count"
def team_ids(c,tid):
    return {r['worker_id'] for r in c.execute('SELECT worker_id FROM worker_task_members WHERE task_id=?',(tid,)).fetchall()}
def team_accounts(c):
    return c.execute('SELECT id,username,display_name,active FROM workers ORDER BY display_name,id').fetchall()
def team_summary(lang,r):
    t=lambda a,b:tr(lang,a,b)
    need=r['required_workers']; assigned=r['assigned_count']
    return f'<div class="details" style="margin:10px 0"><div><small class="muted">{t("المشرف","Supervisor")}</small><br><b>{e(r["supervisor_name"])}</b></div><div><small class="muted">{t("العمال المساعدون (دون المشرف)","Workers (excluding supervisor)")}</small><br><b>{assigned} / {need}</b><br><small class="muted">{t("المتبقي","Unfilled")}: {max(0,need-assigned)}</small></div></div>'
def team_inputs(lang,workers,r=None,selected=()):
    t=lambda a,b:tr(lang,a,b); need=r['required_workers'] if r else 1
    body=f'<label>{t("عدد العمال المطلوب حسب حجم العمل (دون المشرف)","Required workers according to workload (excluding supervisor)")}<input type="number" name="required_workers" min="0" max="100" step="1" value="{need}" required></label><p class="muted">{t("يمكن تحديد العدد الآن واختيار أسماء العمال لاحقاً. لا تحتسب المشرف ضمن العدد.","Set the required headcount now and assign names later. Do not count the supervisor.")}</p><details class="panel"><summary>{t("اختيار العمال بالاسم","Choose team members by name")}</summary>'
    for w in workers:
        if not w['active'] and w['id'] not in selected: continue
        checked=' checked' if w['id'] in selected else ''
        inactive=' · '+t('موقوف','Disabled') if not w['active'] else ''
        body+=f'<label><input type="checkbox" style="width:auto" name="member_{w["id"]}" value="yes"{checked}> {e(w["display_name"])}{inactive}</label>'
    return body+'</details>'
def team_input_values(c,f,supervisor):
    need=int(f.get('required_workers','0'))
    if not 0<=need<=100: raise ValueError('Invalid worker count / عدد العمال غير صالح')
    ids={int(k[7:]) for k,v in f.items() if re.fullmatch(r'member_[0-9]+',k) and v=='yes'}
    ids.discard(supervisor)
    if len(ids)>need: raise ValueError('Assigned workers exceed required count / عدد العمال المختارين أكبر من العدد المطلوب')
    for wid in ids:
        if not c.execute('SELECT id FROM workers WHERE id=? AND active=true',(wid,)).fetchone(): raise ValueError('Worker unavailable / العامل غير متاح')
    return need,ids
def replace_team(c,tid,ids):
    c.execute('DELETE FROM worker_task_members WHERE task_id=?',(tid,))
    for wid in sorted(ids): c.execute('INSERT INTO worker_task_members(task_id,worker_id) VALUES(?,?)',(tid,wid))
def notify_team(c,tid,old_ids,new_ids,title,day,lang):
    for wid in old_ids-new_ids:
        c.execute('DELETE FROM worker_alerts WHERE worker_id=? AND task_id=?',(wid,tid))
        worker_notice(c,wid,None,'message',tr(lang,'تم تغيير إحدى المهام المسندة إليك. راجع جدولك.','An assignment changed. Check your schedule.'))
    for wid in new_ids: worker_notice(c,wid,tid,'changed' if wid in old_ids else 'assigned',title+' · '+str(day))
def task_schedule(lang,r):
    t=lambda a,b:tr(lang,a,b)
    when=e(r['work_date'])
    times=' – '.join(e(r[k]) for k in ('start_time','end_time') if r[k])
    return f'<p><b>{e(project_label(lang,r.get("project_id"),r.get("project_title") or ""))}</b></p><p class="muted"><span class="work-date">{when}</span> · <span class="work-date">{times or t("بدون توقيت محدد","No fixed time")}</span></p>'
def worker_alert_panel(lang,ws,alerts,overdue):
    t=lambda a,b:tr(lang,a,b)
    labels={'assigned':t('مهمة جديدة','New assignment'),'changed':t('تعديل جدول العمل','Schedule updated'),'message':t('رسالة من الإدارة','Message from management')}
    unread=sum(not r['seen'] for r in alerts)
    body=f'<section class="panel"><div class="row"><h2>{t("التنبيهات","Notifications")}</h2><span class="notice-count">{unread} {t("غير مقروءة (آخر 50)","unread (last 50)")}</span></div>'
    if overdue: body+=f'<div class="worker-alert">{len(overdue)} {t("مهمة سابقة لم تكتمل. راجع الجدول.","past scheduled tasks are not completed. Check your schedule.")}</div>'
    if not alerts: body+=f'<p class="muted">{t("لا توجد تنبيهات.","No notifications.")}</p>'
    for r in alerts:
        body+=f'<article class="worker-alert {"read" if r["seen"] else ""}"><b>{e(labels.get(r["kind"],r["kind"]))}</b><p class="worker-note">{e(r["body"])}</p><small>{e(r["created"])}</small>'
        if r['task_id']: body+=f'<p><a href="/workers/task/{r["task_id"]}?lang={lang}">{t("فتح المهمة","Open task")}</a></p>'
        body+='</article>'
    if unread: body+=formstart('/workers/read',lang,ws['csrf'])+btn(t('تحديد الكل كمقروء','Mark all as read'))+'</form>'
    return body+'</section>'
CSS+='''
.attendance-panel{border-top:4px solid #315c47}.attendance-state{padding:10px 14px;border-radius:10px;background:#edf2ec;margin:12px 0}.attendance-open{background:#dcefe0;color:#205c35}.attendance-time{font-variant-numeric:tabular-nums;direction:ltr;unicode-bidi:isolate;white-space:nowrap}.attendance-table{width:100%;border-collapse:collapse;font-size:14px}.attendance-table th,.attendance-table td{padding:10px;border-bottom:1px solid #e2e7e0;text-align:start;vertical-align:top}.attendance-table th{background:#f0f3ed}.attendance-table td{overflow-wrap:anywhere}.attendance-scroll{overflow-x:auto}.attendance-out{background:#934031}.attendance-summary{display:flex;gap:12px;flex-wrap:wrap}.attendance-summary>div{flex:1;min-width:110px;background:#edf2ec;padding:12px;border-radius:10px}.attendance-summary strong{display:block;font-size:24px}
'''
def attendance_local(value):
    if value is None: return '—'
    return datetime.fromtimestamp(value.timestamp()+10800,timezone.utc).strftime('%Y-%m-%d %H:%M')
def attendance_minutes(row):
    if row['clock_out'] is None: return 0
    return max(0,int((row['clock_out']-row['clock_in']).total_seconds()//60))
def attendance_duration(minutes):
    return f'{minutes//60:02d}:{minutes%60:02d}'
def attendance_table(lang,rows,admin=False):
    t=lambda a,b:tr(lang,a,b)
    if not rows: return f'<p class="muted">{t("لا توجد سجلات حضور.","No attendance records.")}</p>'
    headings=([t('العامل','Worker')] if admin else [])+[t('المشروع','Project'),t('الحضور','Clock in'),t('الانصراف','Clock out'),t('الساعات','Hours'),t('ملاحظة','Note')]
    body='<div class="attendance-scroll"><table class="attendance-table"><thead><tr>'+''.join(f'<th scope="col">{e(x)}</th>' for x in headings)+'</tr></thead><tbody>'
    for r in rows:
        body+='<tr>'
        if admin: body+=f'<td>{e(r["display_name"])}</td>'
        finish=attendance_local(r['clock_out']) if r['clock_out'] else t('لم يسجل الانصراف','Still clocked in')
        duration=attendance_duration(attendance_minutes(r)) if r['clock_out'] else '—'
        body+=f'<td><b>{e(r["project_name"])}</b><br><small>{e(project_code(r["project_id"]) or t("سجل سابق","Legacy record"))}</small></td><td><span class="attendance-time">{e(attendance_local(r["clock_in"]))}</span></td><td>{e(finish)}</td><td><span class="attendance-time">{duration}</span></td><td>{e(r["note"] or "—")}</td></tr>'
    return body+'</tbody></table></div>'
def assigned_projects(c,wid):
    return c.execute('SELECT DISTINCT j.id,j.title FROM jobs j JOIN worker_tasks t ON t.project_id=j.id WHERE (t.work_date=? OR (t.work_date<? AND t.status<>3)) AND (t.worker_id=? OR EXISTS(SELECT 1 FROM worker_task_members m WHERE m.task_id=t.id AND m.worker_id=?)) ORDER BY j.title,j.id',(worker_today(),worker_today(),wid,wid)).fetchall()
def attendance_panel(lang,ws,rows=(),history=False):
    t=lambda a,b:tr(lang,a,b); wid=ws['worker_id']
    with db() as c:
        opened=c.execute('SELECT * FROM worker_attendance WHERE worker_id=? AND clock_out IS NULL',(wid,)).fetchone()
        recent=c.execute('SELECT * FROM worker_attendance WHERE worker_id=? ORDER BY clock_in DESC,id DESC LIMIT ?',(wid,100 if history else 8)).fetchall()
        projects=assigned_projects(c,wid)
    body=f'<section class="panel attendance-panel"><h2>{t("الحضور والانصراف","Clock in & out")}</h2><p class="muted">{t("التوقيت يسجل تلقائياً بتوقيت البحرين. يمكنك تسجيل أكثر من مشروع في اليوم، بإنهاء تسجيل المشروع السابق قبل بدء التالي.","Times are recorded automatically in Bahrain time. To work on multiple projects in a day, clock out of one before clocking in to the next.")}</p>'
    if opened:
        body+=f'<div class="attendance-state attendance-open"><b>{t("أنت مسجل في العمل","You are clocked in")}</b><p>{e(project_code(opened["project_id"]))} · {e(opened["project_name"])}</p><span class="attendance-time">{e(attendance_local(opened["clock_in"]))}</span></div>'+formstart('/workers/attendance/out',lang,ws['csrf'])+hidden('id',opened['id'])+field('note',t('ملاحظة العمل (اختيارية)','Work note (optional)'),kind='textarea')+f'<button class="wide attendance-out" type="submit">{t("تسجيل الانصراف","Clock out")}</button></form>'
    else:
        body+=f'<div class="attendance-state">{t("لم تسجل الحضور حالياً","You are not clocked in")}</div>'+formstart('/workers/attendance/in',lang,ws['csrf'])
        if projects: body+=project_select(lang,projects)+btn(t('تسجيل الحضور','Clock in'))+'</form>'
        else: body+=f'<p class="muted">{t("لا توجد مشاريع مسندة إليك حالياً. اطلب من الإدارة ربط مهمتك بالمشروع أولاً.","No assigned projects available. Ask management to link your task to a project first.")}</p></form>'
    body+=f'<h3>{t("سجل حضوري","My attendance history")}</h3>'+attendance_table(lang,recent)
    if not history: body+=f'<p><a href="/workers/attendance?lang={lang}">{t("عرض سجل الحضور (آخر 100 تسجيل)","View attendance (last 100 entries)")}</a></p>'
    else: body+=f'<p><a href="/workers?lang={lang}">{t("العودة لجدول العمل","Back to work schedule")}</a></p>'
    return body+'</section>'
def attendance_worker_page(lang,ws):
    with db() as c:
        rows=c.execute('SELECT t.title,t.work_date FROM worker_tasks t WHERE t.work_date=? AND (t.worker_id=? OR EXISTS(SELECT 1 FROM worker_task_members m WHERE m.task_id=t.id AND m.worker_id=?))',(worker_today(),ws['worker_id'],ws['worker_id'])).fetchall()
    return page(lang,tr(lang,'سجل الحضور','Attendance'),attendance_panel(lang,ws,rows,True))
CSS+='''
.daily-attendance{width:100%;min-width:590px;border-collapse:separate;border-spacing:0;font-size:13px}.daily-attendance th,.daily-attendance td{padding:12px 9px;border-bottom:1px solid #e0e5dc;text-align:start;vertical-align:middle}.daily-attendance th{background:#193e30;color:#fff;white-space:nowrap}.daily-attendance tbody tr:nth-child(even){background:#f7f8f4}.daily-attendance th:first-child,.daily-attendance td:first-child{position:sticky;inset-inline-start:0;z-index:1;min-width:130px;max-width:170px;background:#fff}.daily-attendance th:first-child{background:#193e30;z-index:2}.daily-attendance tbody tr:nth-child(even) td:first-child{background:#f7f8f4}.daily-attendance .worker-name{font-weight:650;overflow-wrap:anywhere}.daily-status{display:inline-block;padding:5px 8px;border-radius:7px;font-size:12px;font-weight:700}.daily-present{background:#dcefe0;color:#205c35}.daily-complete{background:#e1ebf6;color:#244f7a}.daily-missing{background:#fbe4df;color:#98392e}.daily-neutral{background:#e9eee7;color:#526158}.daily-pending{background:#fff0c9;color:#765311}.attendance-details summary{cursor:pointer;font-weight:700;padding:8px 0}.daily-project{max-width:190px;overflow-wrap:anywhere}
'''
def daily_clock(value,day):
    if value is None: return '—'
    local=datetime.fromtimestamp(value.timestamp()+10800,timezone.utc)
    return local.strftime('%H:%M') if local.date()==day else local.strftime('%d/%m %H:%M')
def daily_attendance_rows(workers,rows,day,worker_id,project_id):
    grouped={}
    for r in rows: grouped.setdefault(r['worker_id'],[]).append(r)
    result=[]
    today=worker_today()
    for w in workers:
        if worker_id and w['id']!=worker_id: continue
        entries=grouped.get(w['id'],[])
        if not w['active'] and not entries: continue
        if entries:
            first=min(r['clock_in'] for r in entries)
            still_open=any(r['clock_out'] is None for r in entries)
            last=None if still_open else max(r['clock_out'] for r in entries)
            projects=list(dict.fromkeys((project_code(r['project_id'])+' · ' if r['project_id'] else '')+r['project_name'] for r in entries))
            state='present' if still_open else 'complete'
            minutes=sum(attendance_minutes(r) for r in entries)
        else:
            first=None; last=None; minutes=0; projects=[]
            state='neutral' if project_id or str(day)>today else 'pending' if str(day)==today else 'missing'
        result.append({'name':w['display_name'],'first':first,'last':last,'state':state,'minutes':minutes,'projects':projects,'entries':entries})
    return result
def daily_attendance_table(lang,items,day,project_id):
    t=lambda a,b:tr(lang,a,b)
    labels={'present':t('حاضر','Clocked in'),'complete':t('تم الانصراف','Clocked out'),'missing':t('غياب غير مؤكد','Unconfirmed absence'),'pending':t('لم يسجل الحضور','Not clocked in'),'neutral':t('لا تسجيل للمشروع','No project entry') if project_id else t('لم يحن الموعد','Future date')}
    if not items: return f'<p class="muted">{t("لا يوجد عمال في هذا العرض.","No workers in this view.")}</p>'
    headings=[t('اسم العامل','Worker'),t('الدخول','In'),t('الخروج','Out'),t('الحالة / الغياب','Status / absence'),t('الساعات','Hours'),t('المشاريع','Projects')]
    body='<div class="attendance-scroll"><table class="daily-attendance"><thead><tr>'+''.join(f'<th scope="col">{e(h)}</th>' for h in headings)+'</tr></thead><tbody>'
    for r in items:
        state=r['state']; duration=attendance_duration(r['minutes']) if any(x['clock_out'] is not None for x in r['entries']) else '—'
        project_html='<br>'.join(e(x) for x in r['projects']) or '—'
        body+=f'<tr><td class="worker-name"><bdi>{e(r["name"])}</bdi></td><td><span class="attendance-time">{daily_clock(r["first"],day)}</span></td><td><span class="attendance-time">{daily_clock(r["last"],day)}</span></td><td><span class="daily-status daily-{state}">{e(labels[state])}</span></td><td><span class="attendance-time">{duration}</span></td><td class="daily-project">{project_html}</td></tr>'
    return body+'</tbody></table></div>'
def attendance_admin_page(lang,qs):
    t=lambda a,b:tr(lang,a,b); today=worker_today()
    day=datetime.strptime(qs.get('date',[today])[0],'%Y-%m-%d').date()
    worker_id=int(qs.get('worker',['0'])[0] or '0')
    project_id=int(qs.get('project_id',['0'])[0] or '0')
    if worker_id<0 or project_id<0: raise ValueError('Invalid worker / عامل غير صالح')
    with db() as c:
        workers=c.execute('SELECT id,display_name,active FROM workers ORDER BY display_name,id').fetchall()
        projects=c.execute('SELECT id,title FROM jobs ORDER BY id DESC').fetchall()
        sql='SELECT a.*,w.display_name FROM worker_attendance a JOIN workers w ON w.id=a.worker_id WHERE a.work_date=?'
        args=(day,)
        if worker_id: sql+=' AND a.worker_id=?'; args+=(worker_id,)
        if project_id: sql+=' AND a.project_id=?'; args+=(project_id,)
        rows=c.execute(sql+' ORDER BY w.display_name,a.clock_in,a.id',args).fetchall()
        open_sql='SELECT a.*,w.display_name FROM worker_attendance a JOIN workers w ON w.id=a.worker_id WHERE a.clock_out IS NULL'
        open_args=()
        if worker_id: open_sql+=' AND a.worker_id=?'; open_args=(worker_id,)
        if project_id: open_sql+=' AND a.project_id=?'; open_args+=(project_id,)
        opened=c.execute(open_sql+' ORDER BY a.clock_in',open_args).fetchall()
    opts='<option value="0">'+t('كل العمال','All workers')+'</option>'+''.join(f'<option value="{w["id"]}"{" selected" if w["id"]==worker_id else ""}>{e(w["display_name"])}</option>' for w in workers)
    body=f'<p><a href="/admin/workers?lang={lang}">← {t("إدارة العمال","Manage workers")}</a></p><h1>{t("سجل الحضور والانصراف","Attendance report")}</h1><section class="panel"><form method="get" action="/admin/workers/attendance">{hidden("lang",lang)}<label>{t("التاريخ","Date")}<input type="date" name="date" value="{day}" required></label><label>{t("العامل","Worker")}<select name="worker">{opts}</select></label>{project_select(lang,projects,project_id,all_option=True)}{btn(t("عرض السجل","Show report"))}</form></section>'
    items=daily_attendance_rows(workers,rows,day,worker_id,project_id)
    count=sum(bool(r['entries']) for r in items); completed=sum(r['minutes'] for r in items)
    not_recorded=sum(r['state'] in ('pending','missing') for r in items)
    stats=[(t('عدد العمال','Workers'),len(items)),(t('سجلوا الحضور','Recorded attendance'),count),(t('الساعات المكتملة','Completed hours'),attendance_duration(completed))]
    if not project_id and str(day)<=today: stats.insert(2,(t('بدون تسجيل حضور','No attendance recorded'),not_recorded))
    body+='<section class="panel attendance-panel"><div class="row"><h2>'+t('جدول الحضور اليومي','Daily attendance table')+f'</h2><span class="attendance-time">{day}</span></div><div class="attendance-summary">'+''.join(f'<div><small>{e(label)}</small><strong>{e(value)}</strong></div>' for label,value in stats)+'</div>'
    body+=f'<p class="muted">{t("حرّك الجدول أفقياً لرؤية الساعات والمشاريع. التوقيت بتوقيت البحرين.","Scroll horizontally to see hours and projects. Bahrain local time.")}</p>'+daily_attendance_table(lang,items,day,project_id)
    body+=f'<p class="muted">{t("عدم تسجيل الحضور لا يؤكد الغياب الفعلي أو ينفي الإجازة. يعرض الجدول العمال النشطين حالياً وأي عامل له تسجيل في التاريخ المختار. الدخول أول تسجيل والخروج آخر تسجيل مكتمل، ويظل الخروج فارغاً عند وجود تسجيل مفتوح. الساعات مجموع الفترات المكتملة فقط؛ العمل بعد منتصف الليل يحسب في تاريخ بداية التسجيل.","No attendance record does not establish actual absence or rule out leave. The roster includes currently active workers and anyone with an entry on the selected date. In is the first clock-in; out is the last clock-out, left blank while an entry is open. Hours sum completed intervals only; overnight entries belong to their starting date.")}</p></section>'
    body+=f'<details class="panel attendance-details"><summary>{t("تفاصيل التسجيلات لكل مشروع","Individual project entries")} ({len(rows)})</summary>'+attendance_table(lang,rows,True)+'</details>'
    if opened: body+=f'<details class="panel attendance-details"><summary>{t("جميع التسجيلات المفتوحة حالياً","All currently open entries")} ({len(opened)})</summary>'+attendance_table(lang,opened,True)+'</details>'
    return page(lang,t('الحضور والانصراف','Attendance'),body)
def attendance_action(start,path,lang,f,wid):
    with db() as c:
        c.execute('SELECT id FROM workers WHERE id=? FOR UPDATE',(wid,))
        if path=='/workers/attendance/in':
            if not c.execute('SELECT id FROM worker_attendance WHERE worker_id=? AND clock_out IS NULL',(wid,)).fetchone():
                pid=int(f.get('project_id') or '0')
                p=next((x for x in assigned_projects(c,wid) if x['id']==pid),None)
                if not p: raise ValueError('Select an assigned project / اختر مشروعاً مسنداً إليك')
                c.execute("INSERT INTO worker_attendance(worker_id,project_name,project_id,work_date) VALUES(?,?,?,(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Bahrain')::date)",(wid,p['title'],pid))
        else:
            aid=int(f.get('id','0')); note=str(f.get('note','')).strip()[:4000]
            c.execute('UPDATE worker_attendance SET clock_out=CURRENT_TIMESTAMP,note=? WHERE id=? AND worker_id=? AND clock_out IS NULL',(note,aid,wid))
    return redirect(start,'/workers/attendance?lang='+lang)

def worker_dashboard(lang,ws,view):
    t=lambda a,b:tr(lang,a,b); today=worker_today()
    with db() as c:
        rows=c.execute('SELECT t.*,'+TEAM_FIELDS+' FROM worker_tasks t WHERE t.worker_id=? OR EXISTS(SELECT 1 FROM worker_task_members m WHERE m.task_id=t.id AND m.worker_id=?) ORDER BY t.work_date,t.start_time,t.id',(ws['worker_id'],ws['worker_id'])).fetchall()
        alerts=c.execute('SELECT * FROM worker_alerts WHERE worker_id=? ORDER BY seen,id DESC LIMIT 50',(ws['worker_id'],)).fetchall()
    active=[r for r in rows if r['status']!=3]
    overdue=[r for r in active if str(r['work_date'])<today]
    shown=rows if view=='all' else [r for r in rows if str(r['work_date'])==today] if view=='today' else active
    body=f'<div class="row"><div><h1>{t("جدول عملي","My work schedule")}</h1><p>{t("مرحباً","Welcome")} {e(ws["display_name"])}</p></div>'+formstart('/workers/logout',lang,ws['csrf'])+f'<button class="secondary">{t("خروج","Sign out")}</button></form></div>'
    body+='<div class="stats">'+''.join(f'<div class="stat">{e(label)}<strong>{n}</strong></div>' for label,n in [(t('اليوم','Today'),sum(str(r['work_date'])==today for r in rows)),(t('غير مكتمل','Open'),len(active)),(t('مكتمل','Completed'),len(rows)-len(active))])+'</div>'
    body+=attendance_panel(lang,ws,rows)
    body+=worker_alert_panel(lang,ws,alerts,overdue)
    body+=f'<section class="panel"><div class="row"><h2>{t("المهام","Tasks")}</h2><a href="/workers?lang={lang}&amp;view={e(view)}">{t("تحديث","Refresh")}</a></div><div class="row">'
    for k,label in [('today',t('اليوم','Today')),('open',t('غير مكتملة','Open')),('all',t('الكل','All'))]:
        body+=f'<a class="btn {"secondary" if view!=k else ""}" href="/workers?lang={lang}&amp;view={k}">{label}</a>'
    body+='</div>'
    for r in shown:
        body+=f'<article class="work-card"><div class="row"><h3><a href="/workers/task/{r["id"]}?lang={lang}">{e(r["title"])}</a></h3>{task_status(lang,r["status"])}</div>{task_schedule(lang,r)}{team_summary(lang,r)}</article>'
    if not shown: body+=f'<p class="muted">{t("لا توجد مهام في هذا الجدول.","No tasks in this view.")}</p>'
    return page(lang,t('جدول العمل','Work schedule'),body+'</section>')
def task_select(lang,workers,wid):
    options=''.join(f'<option value="{w["id"]}"{" selected" if w["id"]==wid else ""}>{e(w["display_name"])} ({e(w["username"])})</option>' for w in workers if w['active'] or w['id']==wid)
    return f'<label>{tr(lang,"العامل","Worker")}<select name="worker_id" required><option value="">—</option>{options}</select></label>'
def status_select(lang,st):
    return f'<label>{tr(lang,"حالة العمل","Work status")}<select name="status">'+''.join(f'<option value="{i}"{" selected" if i==st else ""}>{e(x[lang=="en"])}</option>' for i,x in enumerate(WORK_STATUS))+'</select></label>'
def task_form(lang,admin,workers,r=None,selected=()):
    t=lambda a,b:tr(lang,a,b); v=lambda k,d='':r[k] if r else d
    with db() as c:
        projects=c.execute('SELECT id,title FROM jobs ORDER BY id DESC').fetchall()
    return formstart('/admin/workers/task/save',lang,admin['csrf'])+hidden('id',v('id'))+project_select(lang,projects,v('project_id',None))+task_select(lang,workers,v('worker_id',0)).replace(tr(lang,'العامل','Worker'),tr(lang,'المشرف','Supervisor'),1)+team_inputs(lang,workers,r,selected)+field('title',t('عنوان المهمة','Task title'),v('title'),required=True)+field('instructions',t('تعليمات العمل (بدون بيانات خاصة بالزبون)','Work instructions (no private customer data)'),v('instructions'),'textarea')+'<div class="grid">'+field('work_date',t('تاريخ العمل','Work date'),v('work_date',worker_today()),'date',True)+field('start_time',t('وقت البداية','Start time'),v('start_time'),'time')+field('end_time',t('وقت النهاية','End time'),v('end_time'),'time')+status_select(lang,v('status',0))+'</div>'+btn(t('حفظ وإشعار الفريق','Save and notify team'))+'</form>'
def admin_workers(lang,admin):
    t=lambda a,b:tr(lang,a,b)
    with db() as c:
        workers=c.execute('SELECT id,username,display_name,active FROM workers ORDER BY active DESC,display_name,id').fetchall()
        tasks=c.execute('SELECT t.*,'+TEAM_FIELDS+' FROM worker_tasks t ORDER BY t.work_date DESC,t.start_time,t.id DESC LIMIT 200').fetchall()
    body=f'<a href="/admin?lang={lang}">← {t("الإدارة","Admin")}</a><h1>{t("إدارة العمال وجدول العمل","Workers & work schedule")}</h1><p class="muted">{t("كل مهمة لها مشرف وعدد عمال حسب حجم العمل. التوقيت بتوقيت البحرين.","Each task has a supervisor and a staffing target. Times are Bahrain local time.")}</p>'
    body+=f'<section class="panel attendance-panel"><h2>{t("الحضور والانصراف","Attendance")}</h2><p>{t("عرض أوقات حضور العمال وانصرافهم، المشاريع وساعات العمل.","Review clock-in and clock-out times, projects and work hours.")}</p><a class="btn" href="/admin/workers/attendance?lang={lang}">{t("فتح سجل الحضور","Open attendance report")}</a></section>'
    body+=f'<section class="panel"><h2>{t("إضافة عامل","Add worker")}</h2>'+formstart('/admin/workers/account',lang,admin['csrf'])+field('display_name',t('اسم العامل','Worker name'),required=True)+field('username',t('اسم المستخدم (حروف إنجليزية وأرقام)','Username (English letters and numbers)'),required=True)+field('password',t('كلمة مرور خاصة بالعامل (12 حرفاً على الأقل)','Worker password (at least 12 characters)'),kind='password',required=True)+btn(t('إنشاء حساب','Create account'))+'</form></section>'
    body+=f'<section class="panel worker-list"><h2>{t("حسابات العمال","Worker accounts")} ({len(workers)})</h2>'
    for w in workers:
        body+=f'<details><summary>{e(w["display_name"])} · {e(w["username"])} · {t("نشط","Active") if w["active"] else t("موقوف","Disabled")}</summary>'+formstart('/admin/workers/account/reset',lang,admin['csrf'])+hidden('worker_id',w['id'])+field('password',t('كلمة مرور جديدة','New password'),kind='password',required=True)+btn(t('تغيير كلمة المرور','Reset password'))+'</form>'+formstart('/admin/workers/account/toggle',lang,admin['csrf'])+hidden('worker_id',w['id'])+hidden('active','0' if w['active'] else '1')+btn(t('إيقاف الحساب','Disable account') if w['active'] else t('تفعيل الحساب','Enable account'))+'</form></details>'
    body+='</section>'
    if any(w['active'] for w in workers):
        body+=f'<section class="panel"><h2>{t("تعيين عمل وفريق جديد","Assign work and team")}</h2>'+task_form(lang,admin,workers)+'</section>'
        body+=f'<section class="panel"><h2>{t("إرسال تنبيه","Send notification")}</h2>'+formstart('/admin/workers/notice',lang,admin['csrf'])+task_select(lang,workers,0)+field('body',t('نص التنبيه','Notification message'),kind='textarea',required=True)+btn(t('إرسال','Send'))+'</form></section>'
    body+=f'<section class="panel"><h2>{t("جدول مهام العمال (آخر 200)","Worker schedule (latest 200)")}</h2>'
    for r in tasks:
        body+=f'<article class="work-card"><div class="row"><h3><a href="/admin/workers/task/{r["id"]}?lang={lang}">{e(r["title"])}</a></h3>{task_status(lang,r["status"])}</div>{team_summary(lang,r)}{task_schedule(lang,r)}</article>'
    if not tasks: body+=f'<p>{t("لا توجد مهام بعد.","No tasks yet.")}</p>'
    return page(lang,t('إدارة العمال','Manage workers'),body+'</section>')
def task_detail(lang,r,photos,session,admin=False,workers=(),selected=(),members=()):
    t=lambda a,b:tr(lang,a,b); root='/admin/workers' if admin else '/workers'; csrf=session['csrf']
    body=f'<a href="{root}?lang={lang}">← {t("العودة للجدول","Back to schedule")}</a><section class="panel"><div class="row"><h1>{e(r["title"])}</h1>{task_status(lang,r["status"])}</div>{task_schedule(lang,r)}{team_summary(lang,r)}<h3>{t("فريق العمل","Team members")}</h3><p class="worker-note">{e(', '.join(members) or '—')}</p><h3>{t("تعليمات العمل","Work instructions")}</h3><p class="worker-note">{e(r["instructions"] or "—")}</p><h3>{t("آخر ملاحظة من العامل","Latest progress note")}</h3><p class="worker-note">{e(r["progress_note"] or "—")}</p><small class="muted">{e(r["updated"])}</small></section>'
    if admin: body+=f'<section class="panel"><h2>{t("تعديل المهمة","Edit task")}</h2>'+task_form(lang,session,workers,r,selected)+'</section>'
    elif session['worker_id']==r['worker_id']: body+=f'<section class="panel"><h2>{t("تحديث حالة العمل","Update work status")}</h2>'+formstart('/workers/task/status',lang,csrf)+hidden('id',r['id'])+status_select(lang,r['status'])+field('note',t('ملاحظة التقدم أو سبب التوقف','Progress note or reason for delay'),r['progress_note'],'textarea')+btn(t('حفظ التحديث','Save update'))+'</form></section>'
    if not admin and session['worker_id']==r['worker_id']:
        body+=f'<section class="panel"><h2>{t("تحديد عدد العمال وتشكيل الفريق","Set worker count and team")}</h2>'+formstart('/workers/task/team',lang,csrf)+hidden('id',r['id'])+team_inputs(lang,[w for w in workers if w['id']!=r['worker_id']],r,selected)+btn(t('حفظ وإشعار الفريق','Save and notify team'))+'</form></section>'
    body+=f'<section class="panel"><h2>{t("صور المهمة","Task photos")}</h2><p class="muted">{t("هذه الصور داخلية ولا تظهر للزبائن.","These photos are internal and not shown to customers.")}</p>'+formstart(root+'/photo/add',lang,csrf,True)+hidden('id',r['id'])+f'<label>{t("صورة (حتى 8 MB)","Photo (up to 8 MB)")}<input name="image" type="file" accept="image/jpeg,image/png,image/webp" required></label>'+field('caption',t('وصف الصورة','Photo caption'))+btn(t('رفع الصورة','Upload photo'))+'</form><div class="portfolio-grid">'
    for p in photos:
        body+=f'<article class="worker-photo"><a href="{root}/photo/{p["id"]}"><img src="{root}/photo/{p["id"]}" loading="lazy" alt="{e(p["caption"])}"></a><p class="worker-note">{e(p["caption"])}</p><small>{e(p["created"])}</small>'
        if admin: body+=formstart(root+'/photo/delete',lang,csrf)+hidden('photo_id',p['id'])+hidden('id',r['id'])+btn(t('حذف الصورة','Delete photo'))+'</form>'
        body+='</article>'
    return page(lang,t('تفاصيل المهمة','Task details'),body+'</div></section>')
def worker_routes(env,start,path,method,qs,lang,cookies,admin,ip):
    t=lambda a,b:tr(lang,a,b); is_admin=path.startswith('/admin/workers'); root='/admin/workers' if is_admin else '/workers'
    if not is_admin and path=='/workers/login':
        if method=='GET':
            csrf=token(); return response(start,worker_login_page(lang,csrf),extra=[('Set-Cookie',cookie('alz_wlogin',csrf,900))])
        f=formdata(env); csrf=str(f.get('csrf','')); username=str(f.get('username','')).strip().lower()[:40]; password=str(f.get('password',''))[:128]
        if not csrf or not hmac.compare_digest(csrf,cookies.get('alz_wlogin','')): return response(start,'Invalid login request','403 Forbidden')
        if not allowed(('worker-login-user',username),8,300) or not allowed(('worker-login-ip',ip),40,300) or not allowed(('worker-login-global',),120,300): return response(start,worker_login_page(lang,csrf,t('محاولات كثيرة، حاول لاحقاً','Too many attempts')),'429 Too Many Requests')
        with db() as c: w=c.execute('SELECT id,salt,password_hash FROM workers WHERE username=? AND active=true',(username,)).fetchone()
        computed=worker_hash(password,w['salt'] if w else '00'*16)
        if not w or not hmac.compare_digest(computed,w['password_hash']): return response(start,worker_login_page(lang,csrf,t('اسم المستخدم أو كلمة المرور غير صحيحة','Invalid username or password')),'401 Unauthorized')
        raw=token()
        with db() as c:
            c.execute('DELETE FROM worker_sessions WHERE expires<=?',(int(time.time()),))
            c.execute('INSERT INTO worker_sessions(token,worker_id,csrf,expires) VALUES(?,?,?,?)',(digest(raw),w['id'],token(),int(time.time())+28800))
        return redirect(start,'/workers?lang='+lang,[('Set-Cookie',cookie('alz_worker',raw,28800)),('Set-Cookie',cookie('alz_wlogin','',0))])
    session=admin if is_admin else worker_get_session(cookies)
    if not session: return redirect(start,('/login' if is_admin else '/workers/login')+'?lang='+lang) if method=='GET' else response(start,'Unauthorized','401 Unauthorized')
    wid=None if is_admin else session['worker_id']
    def task_query(c,tid,lock=False):
        sql='SELECT t.*,'+TEAM_FIELDS+' FROM worker_tasks t WHERE t.id=?'+('' if is_admin else ' AND (t.worker_id=? OR EXISTS(SELECT 1 FROM worker_task_members m WHERE m.task_id=t.id AND m.worker_id=?))')+(' FOR UPDATE OF t' if lock else '')
        return c.execute(sql,(tid,) if is_admin else (tid,wid,wid)).fetchone()
    if method=='GET':
        if is_admin and path==root+'/attendance': return response(start,attendance_admin_page(lang,qs))
        if not is_admin and path==root+'/attendance': return response(start,attendance_worker_page(lang,session))
        if path==root: return response(start,admin_workers(lang,session) if is_admin else worker_dashboard(lang,session,qs.get('view',['today'])[0] if qs.get('view',['today'])[0] in ('today','open','all') else 'today'))
        if re.fullmatch(root+r'/task/\d+',path):
            tid=int(path.rsplit('/',1)[1])
            with db() as c:
                r=task_query(c,tid)
                if not r: return response(start,'Not found','404 Not Found')
                photos=c.execute('SELECT id,caption,created FROM worker_photos WHERE task_id=? ORDER BY id DESC',(tid,)).fetchall()
                workers=team_accounts(c) if is_admin or r['worker_id']==wid else []
                selected=team_ids(c,tid)
                members=[x['display_name'] for x in c.execute('SELECT w.display_name FROM worker_task_members m JOIN workers w ON w.id=m.worker_id WHERE m.task_id=? AND w.active=true ORDER BY w.display_name',(tid,)).fetchall()]
            return response(start,task_detail(lang,r,photos,session,is_admin,workers,selected,members))
        if re.fullmatch(root+r'/photo/\d+',path):
            pid=int(path.rsplit('/',1)[1])
            with db() as c:
                r=c.execute('SELECT p.image FROM worker_photos p JOIN worker_tasks t ON t.id=p.task_id WHERE p.id=?'+('' if is_admin else ' AND (t.worker_id=? OR EXISTS(SELECT 1 FROM worker_task_members m WHERE m.task_id=t.id AND m.worker_id=?))'),(pid,) if is_admin else (pid,wid,wid)).fetchone()
            return response(start,r['image'],ctype='image/jpeg') if r else response(start,'Not found','404 Not Found')
        return response(start,'Not found','404 Not Found')
    f=formdata(env); csrf=str(f.get('csrf',''))
    if not hmac.compare_digest(csrf,session['csrf']): return response(start,'Invalid CSRF','403 Forbidden')
    if not is_admin and path in ('/workers/attendance/in','/workers/attendance/out'):
        return attendance_action(start,path,lang,f,wid)
    if not is_admin and path=='/workers/logout':
        with db() as c: c.execute('DELETE FROM worker_sessions WHERE token=?',(session['token'],))
        return redirect(start,'/workers/login?lang='+lang,[('Set-Cookie',cookie('alz_worker','',0))])
    if not is_admin and path=='/workers/read':
        with db() as c: c.execute('UPDATE worker_alerts SET seen=true WHERE worker_id=?',(wid,))
        return redirect(start,'/workers?lang='+lang)
    if is_admin and path==root+'/account':
        username=str(f.get('username','')).strip().lower(); name=str(f.get('display_name','')).strip()[:100]
        if not name or not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{2,39}',username): raise ValueError('Invalid worker name or username / اسم مستخدم غير صالح')
        salt,pwh=worker_password(str(f.get('password','')))
        with db() as c:
            if not c.execute('INSERT INTO workers(username,display_name,salt,password_hash) VALUES(?,?,?,?) ON CONFLICT(username) DO NOTHING RETURNING id',(username,name,salt,pwh)).fetchone(): raise ValueError('Username already exists / اسم المستخدم موجود')
        return redirect(start,root+'?lang='+lang)
    if is_admin and path in (root+'/account/reset',root+'/account/toggle'):
        worker_id=int(f.get('worker_id','0'))
        with db() as c:
            if path.endswith('/reset'):
                salt,pwh=worker_password(str(f.get('password','')))
                c.execute('UPDATE workers SET salt=?,password_hash=? WHERE id=?',(salt,pwh,worker_id))
            else: c.execute('UPDATE workers SET active=? WHERE id=?',(f.get('active')=='1',worker_id))
            c.execute('DELETE FROM worker_sessions WHERE worker_id=?',(worker_id,))
        return redirect(start,root+'?lang='+lang)
    if is_admin and path==root+'/notice':
        worker_id=int(f.get('worker_id','0')); body=str(f.get('body','')).strip()[:1000]
        if not body: raise ValueError('Message required / نص التنبيه مطلوب')
        with db() as c:
            if not c.execute('SELECT id FROM workers WHERE id=? AND active=true',(worker_id,)).fetchone(): raise ValueError('Worker unavailable / العامل غير متاح')
            worker_notice(c,worker_id,None,'message',body)
        return redirect(start,root+'?lang='+lang)
    if is_admin and path==root+'/task/save':
        project_id=int(f.get('project_id') or '0')
        tid=int(f.get('id') or '0'); worker_id=int(f.get('worker_id','0')); title=str(f.get('title','')).strip()[:250]; instructions=str(f.get('instructions','')).strip()[:4000]
        day=datetime.strptime(str(f.get('work_date','')),'%Y-%m-%d').date()
        begin=str(f.get('start_time','')); end=str(f.get('end_time','')); status=int(f.get('status','0'))
        for val in (begin,end):
            if val and not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',val): raise ValueError('Invalid time / وقت غير صالح')
        if begin and end and end<begin: raise ValueError('End time precedes start / وقت النهاية قبل البداية')
        if not title or status not in range(4): raise ValueError('Invalid task / مهمة غير صالحة')
        with db() as c:
            if not c.execute('SELECT id FROM workers WHERE id=? AND active=true',(worker_id,)).fetchone(): raise ValueError('Worker unavailable / العامل غير متاح')
            p=c.execute('SELECT id,title FROM jobs WHERE id=?',(project_id,)).fetchone()
            if not p: raise ValueError('Select a registered project / اختر مشروعاً مسجلاً في الإدارة')
            need,ids=team_input_values(c,f,worker_id)
            if tid:
                old=task_query(c,tid,True)
                if not old: return response(start,'Not found','404 Not Found')
                old_ids=team_ids(c,tid)|{old['worker_id']}
                c.execute('UPDATE worker_tasks SET worker_id=?,title=?,instructions=?,work_date=?,start_time=?,end_time=?,status=?,required_workers=?,updated=?,project_id=? WHERE id=?',(worker_id,title,instructions,day,begin,end,status,need,now(),project_id,tid))
            else:
                old_ids=set()
                tid=c.execute('INSERT INTO worker_tasks(worker_id,title,instructions,work_date,start_time,end_time,status,required_workers,updated,project_id) VALUES(?,?,?,?,?,?,?,?,?,?) RETURNING id',(worker_id,title,instructions,day,begin,end,status,need,now(),project_id)).fetchone()['id']
            replace_team(c,tid,ids)
            notify_team(c,tid,old_ids,ids|{worker_id},project_code(project_id)+' · '+title,day,lang)
        return redirect(start,root+'/task/'+str(tid)+'?lang='+lang)
    if not is_admin and path==root+'/task/team':
        tid=int(f.get('id','0'))
        with db() as c:
            r=task_query(c,tid,True)
            if not r or r['worker_id']!=wid: return response(start,'Forbidden','403 Forbidden')
            need,ids=team_input_values(c,f,wid); old_ids=team_ids(c,tid)
            c.execute('UPDATE worker_tasks SET required_workers=?,updated=? WHERE id=?',(need,now(),tid))
            replace_team(c,tid,ids)
            notify_team(c,tid,old_ids,ids,r['title'],r['work_date'],lang)
        return redirect(start,root+'/task/'+str(tid)+'?lang='+lang)
    if not is_admin and path==root+'/task/status':
        tid=int(f.get('id','0')); status=int(f.get('status','0')); note=str(f.get('note','')).strip()[:4000]
        if status not in range(4): raise ValueError('Invalid status / حالة غير صالحة')
        with db() as c:
            r=task_query(c,tid,True)
            if not r or r['worker_id']!=wid: return response(start,'Forbidden','403 Forbidden')
            c.execute('UPDATE worker_tasks SET status=?,progress_note=?,updated=? WHERE id=? AND worker_id=?',(status,note,now(),tid,wid))
        return redirect(start,root+'/task/'+str(tid)+'?lang='+lang)
    if path==root+'/photo/add':
        tid=int(f.get('id','0'))
        with db() as c:
            if not task_query(c,tid,True): return response(start,'Not found','404 Not Found')
            if c.execute('SELECT count(*) AS n FROM worker_photos WHERE task_id=?',(tid,)).fetchone()['n']>=8: raise ValueError('Maximum 8 photos per task / 8 صور لكل مهمة')
            image=portfolio_image(f.get('image',b''))
            c.execute('INSERT INTO worker_photos(task_id,caption,image,created) VALUES(?,?,?,?)',(tid,str(f.get('caption',''))[:250],image,now()))
            c.execute('UPDATE worker_tasks SET updated=? WHERE id=?',(now(),tid))
        return redirect(start,root+'/task/'+str(tid)+'?lang='+lang)
    if is_admin and path==root+'/photo/delete':
        tid=int(f.get('id','0'))
        with db() as c: c.execute('DELETE FROM worker_photos WHERE id=? AND task_id=?',(int(f.get('photo_id','0')),tid))
        return redirect(start,root+'/task/'+str(tid)+'?lang='+lang)
    return response(start,'Not found','404 Not Found')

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
        if path in ('/workers','/admin/workers') or path.startswith(('/workers/','/admin/workers/')):
            return worker_routes(env,start,path,method,qs,lang,cookies,s,ip)
        if path=='/' and method=='GET': return response(start,home(lang))
        if path=='/about' and method=='GET': return response(start,about_page(lang))
        if path=='/portfolio' and method=='GET': return response(start,gallery_page(lang,max(0,min(100,int(qs.get('p',['0'])[0])))))
        if method=='GET' and re.fullmatch(r'/portfolio/image/\d+',path):
            with db() as c: r=c.execute('SELECT image FROM portfolio WHERE id=?',(int(path.rsplit('/',1)[1]),)).fetchone()
            return response(start,r['image'],ctype='image/jpeg') if r else response(start,'Not found','404 Not Found')
        if path=='/track' and method=='GET': return response(start,tracking(lang))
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
            if path=='/company/save':
                a=str(f.get('about_ar','')).strip()[:4000]; b=str(f.get('about_en','')).strip()[:4000]; contact=str(f.get('contact','')).strip()[:1000]
                if not a or not b: raise ValueError('Both profiles are required / النبذة باللغتين مطلوبة')
                with db() as c: c.execute('INSERT INTO company_profile(id,about_ar,about_en,contact) VALUES(1,?,?,?) ON CONFLICT(id) DO UPDATE SET about_ar=EXCLUDED.about_ar,about_en=EXCLUDED.about_en,contact=EXCLUDED.contact',(a,b,contact))
                return redirect(start,'/admin/portfolio?lang='+lang)
            if path=='/portfolio/add':
                if f.get('public_confirm')!='yes': raise ValueError('Public permission required / الموافقة على النشر مطلوبة')
                title_ar=str(f.get('title_ar','')).strip()[:250]; title_en=str(f.get('title_en','')).strip()[:250]
                desc_ar=str(f.get('description_ar','')).strip()[:4000]; desc_en=str(f.get('description_en','')).strip()[:4000]
                if not title_ar: raise ValueError('Project title required / العنوان مطلوب')
                image=portfolio_image(f.get('image',b''))
                with db() as c:
                    c.execute('LOCK TABLE portfolio IN SHARE ROW EXCLUSIVE MODE')
                    if c.execute('SELECT count(*) AS n FROM portfolio').fetchone()['n']>=60: raise ValueError('Gallery limit: 60 photos / الحد الأقصى 60 صورة')
                    c.execute('INSERT INTO portfolio(title_ar,title_en,description_ar,description_en,image,created) VALUES(?,?,?,?,?,?)',(title_ar,title_en,desc_ar,desc_en,image,now()))
                return redirect(start,'/admin/portfolio?lang='+lang)
            if path=='/portfolio/delete':
                with db() as c: c.execute('DELETE FROM portfolio WHERE id=?',(int(f.get('id','0')),))
                return redirect(start,'/admin/portfolio?lang='+lang)
            if path=='/job/delete':
                jid=int(f.get('id','0'))
                if f.get('confirm')!='yes': raise ValueError('Confirm deletion / يرجى تأكيد الحذف')
                with db() as c:
                    j=c.execute('SELECT id,title FROM jobs WHERE id=? FOR UPDATE',(jid,)).fetchone()
                    if not j: return response(start,'Not found','404 Not Found')
                    deps=project_dependencies(c,jid)
                    if deps['tasks'] or deps['attendance']:
                        return response(start,project_delete_page(lang,s,j,deps),'409 Conflict')
                    c.execute('DELETE FROM jobs WHERE id=?',(jid,))
                return redirect(start,'/admin?lang='+lang)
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
            if path=='/admin/portfolio': return response(start,gallery_page(lang,max(0,min(100,int(qs.get('p',['0'])[0]))),s))
            if path=='/job/new': return response(start,jobpage(lang,s))
            if re.fullmatch(r'/job/\d+/delete',path):
                jid=int(path.split('/')[2])
                with db() as c:
                    j=c.execute('SELECT id,title FROM jobs WHERE id=?',(jid,)).fetchone()
                    if not j: return response(start,'Not found','404 Not Found')
                    deps=project_dependencies(c,jid)
                return response(start,project_delete_page(lang,s,j,deps))
            if re.fullmatch(r'/job/\d+',path):
                with db() as c: j=c.execute('SELECT * FROM jobs WHERE id=?',(int(path.split('/')[-1]),)).fetchone()
                if j: return response(start,jobpage(lang,s,j))
        return response(start,'Not found','404 Not Found')
    except (ValueError,UnicodeError) as ex:
        back='/admin/workers' if path.startswith('/admin/workers') else '/workers' if path.startswith('/workers') else '/admin'
        return response(start,page(lang,'Error',f'<div class="panel"><p class="err">{e(str(ex))}</p><a href="{back}?lang={lang}">{t("العودة","Back")}</a></div>'),'400 Bad Request')

if __name__=='__main__':
    from wsgiref.simple_server import make_server
    with make_server('127.0.0.1',int(os.getenv('PORT','8080')),app) as server:
        print('Local development only: http://127.0.0.1:'+os.getenv('PORT','8080'),flush=True); server.serve_forever()
