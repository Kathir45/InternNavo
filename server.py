import os, json, sqlite3, secrets, hashlib, hmac, time, re, urllib.request, urllib.parse, urllib.error, threading, socket, http.client, argparse
from pathlib import Path
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from http.cookies import SimpleCookie
from datetime import datetime, timezone
from contextlib import closing
from catalog import PROGRAMS, RESOURCES
from task_details import DETAILS
import documents, notifications, learning_resources
from config_loader import load_env, present
for program in PROGRAMS:
 program['taskDetails']=[dict(zip(('objective','requirements','deliverables','checks'),d)) for d in DETAILS[program['id']]]
BASE=Path(__file__).resolve().parent
ENV_LOADED=load_env(BASE/'.env')
DB=Path(os.getenv('DATABASE_PATH', str(BASE/'platform.sqlite')))
BRAND='InternNavo'; URL=os.getenv('APP_BASE_URL','http://localhost:8000').rstrip('/')
try:
 FEE=int(os.getenv('CERTIFICATE_FEE_PAISE','0').strip())
 if FEE<0:raise ValueError()
except ValueError:
 raise ValueError('CERTIFICATE_FEE_PAISE must be a nonnegative integer in paise.') from None
PAYMENT_FORM_URL='https://forms.gle/K12Wf3hYTzntfNvYA'
P={p['id']:p for p in PROGRAMS}
VERSION='0.8.1'
INSTANCE=secrets.token_hex(8)
ROUTE_BUILD='vercel-postgres-081'
REVIEW_SECONDS=72*3600
RECHECK_SECONDS=3600
AUTOMATION_KEYS=('AUTO_APPROVE_APPLICATIONS','AUTO_APPROVE_TASKS')
def automation_data(c): return {k:setting(c,k) for k in AUTOMATION_KEYS}
def email_data(c): return {'mailEnabled':notifications.enabled(),'sender':os.getenv('BREVO_SENDER_EMAIL','').strip(),'emails':rows(c,'SELECT o.id,o.kind,o.recipient,o.status,o.attempts,o.last_error,o.next_attempt,o.provider_id,e.program FROM email_outbox o JOIN enrollments e ON e.id=o.enrollment ORDER BY o.id DESC')}
def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
def db():
 if os.getenv('DATABASE_URL'):
  from cloud_db import connect
  return connect()
 if os.getenv('VERCEL')=='1':raise APIError(503,'Database not configured. Set DATABASE_URL and run the database setup.')
 c=sqlite3.connect(DB, timeout=10); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
def rows(c,q,args=()): return [dict(r) for r in c.execute(q,args)]
def one(c,q,args=()):
 r=c.execute(q,args).fetchone(); return dict(r) if r else None
def pw(password,salt=None):
 salt=salt or secrets.token_hex(16); return salt+':'+hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
def init():
 if os.getenv('DATABASE_URL'):
  raise RuntimeError('For PostgreSQL, run python setup_database.py before starting the app.')
 with closing(db()) as c, c:
  c.executescript('''
  CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,name TEXT NOT NULL,email TEXT UNIQUE NOT NULL,password TEXT NOT NULL,role TEXT NOT NULL DEFAULT 'student',skills TEXT DEFAULT '[]',goal TEXT DEFAULT '',language TEXT DEFAULT 'English');
  CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id INTEGER REFERENCES users(id),expires INTEGER);
  CREATE TABLE IF NOT EXISTS enrollments(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id),program TEXT NOT NULL,status TEXT DEFAULT 'pending',created TEXT NOT NULL,approved TEXT,fee INTEGER NOT NULL,UNIQUE(user_id,program));
  CREATE TABLE IF NOT EXISTS submissions(id INTEGER PRIMARY KEY,enrollment INTEGER REFERENCES enrollments(id),task INTEGER NOT NULL,repo TEXT NOT NULL,description TEXT NOT NULL,status TEXT DEFAULT 'pending',score INTEGER,feedback TEXT DEFAULT '',UNIQUE(enrollment,task));
  CREATE TABLE IF NOT EXISTS progress(user_id INTEGER REFERENCES users(id),skill TEXT,PRIMARY KEY(user_id,skill));
  CREATE TABLE IF NOT EXISTS certificates(id TEXT PRIMARY KEY,enrollment INTEGER UNIQUE REFERENCES enrollments(id),student TEXT,program TEXT,issued TEXT,started TEXT,issuer TEXT,status TEXT DEFAULT 'valid');
  CREATE TABLE IF NOT EXISTS payments(id TEXT PRIMARY KEY,enrollment INTEGER REFERENCES enrollments(id),amount INTEGER,gateway_id TEXT UNIQUE,checkout TEXT,status TEXT DEFAULT 'created',utr TEXT UNIQUE,created TEXT);
  CREATE TABLE IF NOT EXISTS payment_issues(id INTEGER PRIMARY KEY, enrollment INTEGER NOT NULL REFERENCES enrollments(id), name TEXT NOT NULL, email TEXT NOT NULL, comments TEXT NOT NULL, screenshot BLOB NOT NULL, status TEXT NOT NULL DEFAULT 'pending', created TEXT NOT NULL, resolved_at TEXT, resolved_by INTEGER REFERENCES users(id));
  CREATE UNIQUE INDEX IF NOT EXISTS one_pending_payment_issue ON payment_issues(enrollment) WHERE status='pending';
  CREATE TABLE IF NOT EXISTS manual_payment_audit(payment_id TEXT PRIMARY KEY REFERENCES payments(id), enrollment INTEGER NOT NULL REFERENCES enrollments(id), admin_id INTEGER NOT NULL REFERENCES users(id), utr TEXT NOT NULL, amount INTEGER NOT NULL, note TEXT NOT NULL, created TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS events(delivery TEXT PRIMARY KEY,created TEXT);
  CREATE TABLE IF NOT EXISTS roadmaps(user_id INTEGER PRIMARY KEY REFERENCES users(id),fingerprint TEXT,content TEXT);
  CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS email_outbox(id INTEGER PRIMARY KEY,enrollment INTEGER REFERENCES enrollments(id),kind TEXT,recipient TEXT,subject TEXT,body TEXT,status TEXT DEFAULT 'pending',attempts INTEGER DEFAULT 0,next_attempt INTEGER DEFAULT 0,provider_id TEXT DEFAULT '',UNIQUE(enrollment,kind));
  CREATE TABLE IF NOT EXISTS discovered(id TEXT PRIMARY KEY,skill TEXT,title TEXT,url TEXT,status TEXT DEFAULT 'pending');
  ''')
  if 'fetched_at' not in {r[1] for r in c.execute('PRAGMA table_info(discovered)')}:
   c.execute("ALTER TABLE discovered ADD COLUMN fetched_at INTEGER NOT NULL DEFAULT 0")
  c.execute('CREATE TABLE IF NOT EXISTS resource_fetches(skill TEXT PRIMARY KEY, fetched_at INTEGER NOT NULL)')
  learning_resources.expire(c)
  if 'approval_mode' not in {r[1] for r in c.execute('PRAGMA table_info(submissions)')}:
   c.execute("ALTER TABLE submissions ADD COLUMN approval_mode TEXT DEFAULT 'manual'")
  # Existing pending rows have no reliable submission date. Give them a full review window on upgrade.
  cols={r[1] for r in c.execute('PRAGMA table_info(submissions)')}
  for name,definition in [('submitted_at','INTEGER'),('next_check','INTEGER'),('revision','TEXT')]:
   if name not in cols:c.execute(f'ALTER TABLE submissions ADD COLUMN {name} {definition}')
  stamp=int(time.time())
  c.execute("UPDATE submissions SET submitted_at=?,next_check=?,revision=lower(hex(randomblob(16))) WHERE status='pending' AND submitted_at IS NULL",(stamp,stamp+REVIEW_SECONDS))
  c.execute('CREATE INDEX IF NOT EXISTS submission_due ON submissions(status,next_check)')
  if 'last_error' not in {r[1] for r in c.execute('PRAGMA table_info(email_outbox)')}:
   c.execute("ALTER TABLE email_outbox ADD COLUMN last_error TEXT DEFAULT ''")
  c.execute("UPDATE email_outbox SET status='pending' WHERE status='sending'")
  if 'supabase_uid' not in {r[1] for r in c.execute('PRAGMA table_info(users)')}:
   c.execute('ALTER TABLE users ADD COLUMN supabase_uid TEXT')
  c.execute('CREATE UNIQUE INDEX IF NOT EXISTS users_supabase_uid ON users(supabase_uid)')
  # Keep historic IDs and retain the original issuer in a migration audit table.
  c.execute('CREATE TABLE IF NOT EXISTS issuer_rebrand_history(certificate_id TEXT PRIMARY KEY, previous_issuer TEXT NOT NULL, changed_at TEXT NOT NULL)')
  c.execute("INSERT OR IGNORE INTO issuer_rebrand_history SELECT id,issuer,? FROM certificates WHERE lower(trim(issuer)) IN ('clyne','clyne internships','internforu')",(now(),))
  c.execute("UPDATE certificates SET issuer=? WHERE lower(trim(issuer)) IN ('clyne','clyne internships','internforu')",(BRAND,))
  for previous in ("CLYNE Internships","CLYNE","internforu","Internforu"):
   suffix="\n\n"+previous
   c.execute("UPDATE email_outbox SET body=substr(body,1,length(body)-?)||? WHERE status IN ('pending','failed') AND substr(body,-?)=?",(len(suffix),"\n\n"+BRAND,len(suffix),suffix))
  c.execute("UPDATE email_outbox SET subject=substr(subject,1,length(subject)-?)||? WHERE status IN ('pending','failed') AND lower(substr(subject,-?))=' | internforu'",(len(' | internforu'),' | '+BRAND,len(' | internforu')))
  c.execute("UPDATE email_outbox SET body=replace(body,?,?) WHERE status IN ('pending','failed')",('Sign in to internforu and open My Internships.','Sign in to InternNavo and open My Internships.'))
  c.execute("UPDATE email_outbox SET status='cancelled',last_error='Task completion notification retired in v0.6.1.' WHERE kind='tasks_complete' AND status IN ('pending','failed','sending')")
  # Repair missing unlock notifications without re-sending accepted messages.
  recover_unlock_emails(c)
  email=os.getenv('ADMIN_EMAIL','').strip().lower(); password=os.getenv('ADMIN_PASSWORD','')
  if email and len(password)>=12 and password!='change-this-to-a-long-unique-password':
   c.execute("INSERT OR IGNORE INTO users(name,email,password,role) VALUES(?,?,?,'admin')",('Administrator',email,pw(password)))
def require(ok,msg='Forbidden',status=403):
 if not ok: raise APIError(status,msg)
class APIError(Exception):
 def __init__(self,status,msg): self.status=status; self.msg=msg

def eligible(c,e): return e['status']=='approved' and c.execute("SELECT count(*) FROM submissions WHERE enrollment=? AND status='accepted' AND (score>=60 OR approval_mode='automatic')",(e['id'],)).fetchone()[0]>=3
def paid(c,e): return e['fee']==0 or bool(one(c,"SELECT id FROM payments WHERE enrollment=? AND status='reconciled'",(e['id'],)))
def setting(c,key):
 r=one(c,'SELECT value FROM settings WHERE key=?',(key,));return (r['value'] if r else os.getenv(key,'true')).lower()=='true'
def repo_check(repo):
 """Return (accepted, safe explanation); never accept an unavailable repository."""
 try:
  parsed=urllib.parse.urlsplit(repo)
  if parsed.scheme!='https' or parsed.hostname!='github.com' or parsed.username or parsed.password or parsed.port or parsed.query or parsed.fragment:return False,'Invalid GitHub repository URL.'
  parts=parsed.path.strip('/').split('/')
 except (ValueError,TypeError):return False,'Invalid GitHub repository URL.'
 if len(parts)!=2 or not all(re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',x) for x in parts):return False,'Invalid repository URL.'
 base='https://api.github.com/repos/'+ '/'.join(urllib.parse.quote(x,safe='') for x in parts)
 headers={'Accept':'application/vnd.github+json','User-Agent':'InternNavo'}
 def get(url):
  req=urllib.request.Request(url,headers=headers)
  token=os.getenv('GITHUB_TOKEN','').strip()
  if token:req.add_unredirected_header('Authorization','Bearer '+token)
  with urllib.request.urlopen(req,timeout=10) as res:return json.load(res)
 try:
  data=get(base)
  if data.get('private') is not False:return False,'Repository is not confirmed public.'
  if data.get('disabled',False):return False,'Repository is disabled.'
  # Repository size is rounded to KB and may be zero for a tiny valid project.
  if not isinstance(data.get('size'),(int,float)) or data['size']<=0:
   files=get(base+'/contents')
   if not isinstance(files,list) or not files:return False,'Repository has no visible project files.'
  return True,'Public non-empty repository verified.'
 except urllib.error.HTTPError as exc:
  code=exc.code; exc.close()
  if code in (403,429):return False,f'GitHub HTTP {code}: request blocked or API rate limit reached. Retry later.'
  if code==404:return False,'GitHub HTTP 404: repository is missing, private or inaccessible.'
  if code==409:return False,'GitHub HTTP 409: repository is empty or unavailable.'
  return False,f'GitHub HTTP {code}: verification unavailable. Retry later.'
 except (OSError,ValueError,TypeError,AttributeError):return False,'GitHub connection or response failed. Check internet access and retry.'
def review_feedback(c,stamp):
 return ('Pending administrator review. Public repositories may be automatically approved after 72 hours.' if setting(c,'AUTO_APPROVE_TASKS') else 'Pending administrator review. Automatic approval is disabled.')
def evaluate_due(c,sub,stamp=None):
 """Recheck only after the review window, and never overwrite a manual decision or newer submission."""
 stamp=int(time.time()) if stamp is None else stamp
 if sub.get('submitted_at') is None:
  c.execute("UPDATE submissions SET submitted_at=?,next_check=?,revision=? WHERE id=? AND status='pending' AND submitted_at IS NULL",(stamp,stamp+REVIEW_SECONDS,secrets.token_hex(16),sub['id']))
  return {'ok':True,'status':'pending','feedback':review_feedback(c,stamp)}
 if stamp<sub['submitted_at']+REVIEW_SECONDS or not setting(c,'AUTO_APPROVE_TASKS'):
  return {'ok':True,'status':'pending','feedback':review_feedback(c,stamp)}
 result=repo_check(sub['repo']); ok,reason=result if isinstance(result,tuple) else (bool(result),'Repository verification did not pass.')
 # Re-read settings and eligibility after the external request, under the SQLite write lock.
 if not c.in_transaction:c.execute('BEGIN IMMEDIATE')
 if not setting(c,'AUTO_APPROVE_TASKS'):
  return {'ok':True,'status':'pending','feedback':'Automatic approval is disabled. Awaiting manual review.'}
 feedback='Automatically approved after the 72-hour review window: public non-empty repository verified. Code quality has not been assessed.' if ok else 'Awaiting manual review. '+reason
 status='accepted' if ok else 'pending'
 changed=c.execute("UPDATE submissions SET status=?,feedback=?,score=NULL,approval_mode=?,next_check=? WHERE id=? AND status='pending' AND revision=? AND submitted_at=? AND EXISTS (SELECT 1 FROM enrollments e WHERE e.id=submissions.enrollment AND e.status='approved')",(status,feedback,'automatic' if ok else 'manual',None if ok else stamp+RECHECK_SECONDS,sub['id'],sub['revision'],sub['submitted_at']))
 if not changed.rowcount:
  current=one(c,'SELECT status,feedback FROM submissions WHERE id=?',(sub['id'],))
  return {'ok':True,**(current or {'status':'pending','feedback':'Submission changed; refresh.'})}
 if ok:milestones(c,sub['enrollment'])
 return {'ok':True,'status':status,'feedback':feedback}
def process_due_reviews(stamp=None,limit=20):
 stamp=int(time.time()) if stamp is None else stamp
 with closing(db()) as c:
  if not setting(c,'AUTO_APPROVE_TASKS'):return
  due=rows(c,"SELECT s.* FROM submissions s JOIN enrollments e ON e.id=s.enrollment WHERE s.status='pending' AND e.status='approved' AND s.submitted_at<=? AND s.next_check<=? ORDER BY s.next_check,s.id LIMIT ?",(stamp-REVIEW_SECONDS,stamp,limit))
 for sub in due:
  with closing(db()) as c,c:
   if os.getenv('DATABASE_URL'):c.execute('BEGIN IMMEDIATE')
   evaluate_due(c,sub,stamp)
def start_review_worker():
 stop=threading.Event()
 def loop():
  while not stop.is_set():
   try:process_due_reviews()
   except Exception as exc:print('Review worker error:',type(exc).__name__,flush=True)
   stop.wait(60)
 threading.Thread(target=loop,daemon=True).start();return stop
def queue_email(c,e,kind,subject,body):
 u=one(c,'SELECT name,email FROM users WHERE id=?',(e['user_id'],))
 # Localhost is reachable only on the machine hosting the development server.
 link=URL+'/dashboard?tab='+('certificates' if kind=='certificate_unlocked' else 'internships')+'&enrollment='+str(e['id'])
 destination=('Open your dashboard: '+link if urllib.parse.urlsplit(URL).hostname not in ('localhost','127.0.0.1','::1') else 'Sign in to InternNavo and open My Internships. (The current development server is local-only.)')
 c.execute('INSERT OR IGNORE INTO email_outbox(enrollment,kind,recipient,subject,body) VALUES(?,?,?,?,?)',(e['id'],kind,u['email'],subject,'Hello '+u['name']+',\n\n'+body+'\n\n'+destination+'\n\n'+BRAND))
def application_approved(c,eid):
 e=one(c,'SELECT * FROM enrollments WHERE id=?',(eid,))
 if not e or e['status']!='approved':return
 program=P[e['program']]['title']
 queue_email(c,e,'application_approved',f'Application approved – {program} | InternNavo',f'Congratulations! Your application for the {program} virtual internship has been approved. You are now enrolled. Your offer letter, full task guide and learning resources are available in your dashboard. Complete at least three of the five project tasks and meet the applicable review and certificate requirements to unlock your completion certificate.')
def milestones(c,eid):
 e=one(c,'SELECT * FROM enrollments WHERE id=?',(eid,))
 if not e or not eligible(c,e) or not paid(c,e):return
 c.execute("UPDATE payment_issues SET status='resolved',resolved_at=? WHERE enrollment=? AND status='pending'",(now(),eid))
 program=P[e['program']]['title']
 queue_email(c,e,'certificate_unlocked',f'Certificate unlocked – {program} | InternNavo',f'Congratulations! Your {program} completion certificate is ready to issue and download. Visit your internship dashboard to claim it.')
def recover_unlock_emails(c):
 # Only currently eligible, paid enrollments with no existing unlock message.
 # Existing failed messages remain visible and can be retried by an administrator.
 for e in rows(c,"""SELECT e.id,e.program FROM enrollments e
 WHERE e.status='approved' AND NOT EXISTS(SELECT 1 FROM email_outbox o WHERE o.enrollment=e.id AND o.kind='certificate_unlocked')
 AND NOT EXISTS(SELECT 1 FROM certificates cert WHERE cert.enrollment=e.id AND cert.status<>'valid')"""):
  if e['program'] in P: milestones(c,e['id'])

def startup_configuration():
 print('Configuration file: '+str(BASE/'.env')+(' (found)' if ENV_LOADED else ' (not found)'),flush=True)
 for key in ('BREVO_API_KEY','BREVO_SENDER_EMAIL'):
  print(key+': '+('configured' if present(os.getenv(key)) else 'MISSING or placeholder'),flush=True)
 print('Certificate payments: manual verification via Google Form',flush=True)
 # Fetch only the exact issuer-provided URL, once per startup if no valid local asset exists.
 # Do not make a network request while generating PDFs.
 if not documents.signature_path(os.getenv('CERTIFICATE_SIGNATURE_FILE',''),BASE):
  try:
   from install_signature import install
   install(timeout=8)
  except Exception:
   print('PDF signature NOT installed. Run python install_signature.py with the original local image. PDFs use electronic-signature fallback until installed.',flush=True)
 print('PDF signature: '+('installed' if documents.signature_path(os.getenv('CERTIFICATE_SIGNATURE_FILE',''),BASE) else 'MISSING'),flush=True)

def http_json(url,body=None,headers=None):
 req=urllib.request.Request(url,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json',**(headers or {})})
 try:
  with urllib.request.urlopen(req,timeout=12) as res: return json.load(res)
 except (OSError,ValueError): raise APIError(502,'External provider unavailable or rejected the request.')
def cloud_auth_enabled(): return os.getenv('AUTH_PROVIDER','local').lower()=='supabase'
def supabase_auth(endpoint,body=None,token=None):
 base=os.getenv('SUPABASE_URL','').rstrip('/'); key=os.getenv('SUPABASE_PUBLISHABLE_KEY') or os.getenv('SUPABASE_ANON_KEY')
 parsed=urllib.parse.urlsplit(base)
 require(parsed.scheme=='https' and parsed.hostname and parsed.hostname.endswith('.supabase.co') and not parsed.username and not parsed.port and not parsed.path and not parsed.query and not parsed.fragment and key,'Configure Supabase URL and publishable key.',503)
 req=urllib.request.Request(base+'/auth/v1/'+endpoint,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json','apikey':key,**({'Authorization':'Bearer '+token} if token else {})})
 try:
  with urllib.request.urlopen(req,timeout=12) as res: return json.load(res)
 except urllib.error.HTTPError as e:
  if e.code in (400,401,403,422): raise APIError(401,'Authentication failed. Check your credentials and confirm your email.')
  if e.code==429: raise APIError(429,'Authentication rate limit reached. Try again later.')
  raise APIError(502,'Supabase authentication is unavailable.')
 except (OSError,ValueError): raise APIError(502,'Supabase authentication is unavailable.')
def supabase_student(c,token):
 require(isinstance(token,str) and bool(token),'Sign in after confirming your email.',401)
 u=supabase_auth('user',token=token); sub=str(u.get('id','')); email=str(u.get('email','')).strip().lower()
 require(re.fullmatch(r'[0-9a-fA-F-]{36}',sub) and email and u.get('email_confirmed_at'),'Confirm your email before signing in.',401)
 linked=one(c,'SELECT * FROM users WHERE supabase_uid=?',(sub,))
 if linked:
  require(linked['role']=='student','Invalid student account',403); return linked['id']
 require(not one(c,'SELECT id FROM users WHERE email=?',(email,)),'This email belongs to an existing local account. Contact the administrator for migration.',409)
 name=str((u.get('user_metadata') or {}).get('full_name') or email.split('@')[0])[:80]
 return c.execute('INSERT INTO users(name,email,password,supabase_uid) VALUES(?,?,?,?)',(name,email,pw(secrets.token_urlsafe(48)),sub)).lastrowid
def origin_allowed(origin):
 if not origin or origin==URL: return True
 try:
  a=urllib.parse.urlsplit(origin); b=urllib.parse.urlsplit(URL)
  ah=(a.hostname or '').lower(); bh=(b.hostname or '').lower(); ap=a.port or (443 if a.scheme=='https' else 80); bp=b.port or (443 if b.scheme=='https' else 80)
  return a.scheme==b.scheme=='http' and ah in ('localhost','127.0.0.1') and bh in ('localhost','127.0.0.1') and ap==bp
 except ValueError:
  return False

def certificate_response(cert):
 require(cert and cert['status']=='valid','Certificate not available',404)
 data=documents.certificate(cert,URL,os.getenv('CERTIFICATE_SIGNATORY',''),os.getenv('CERTIFICATE_SIGNATORY_TITLE','Internship Programme Administration'),documents.signature_path(os.getenv('CERTIFICATE_SIGNATURE_FILE',''),BASE),BASE)
 return (200,data,'application/pdf',{'Content-Disposition':'attachment; filename="'+cert['id']+'.pdf"','X-Robots-Tag':'noindex, nofollow, noarchive'})

class ExclusiveHTTPServer(ThreadingHTTPServer):
 # SO_REUSEADDR can permit overlapping listeners on Windows. Never share our port.
 allow_reuse_address=False
 allow_reuse_port=False
 def server_bind(self):
  if os.name=='nt':
   self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
  super().server_bind()

class Handler(BaseHTTPRequestHandler):
 def send_data(self,status,data,kind='application/json',headers=None):
  if isinstance(data,(dict,list)): data=json.dumps(data).encode()
  elif isinstance(data,str): data=data.encode()
  try:
   self.send_response(status); self.send_header('Content-Type',kind); self.send_header('Content-Length',str(len(data))); self.send_header('Cache-Control','no-store'); self.send_header('X-Internforu-Version',VERSION); self.send_header('X-Internforu-Instance',INSTANCE); self.send_header('X-Internforu-Route',getattr(self,'route_name','core')); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','strict-origin-when-cross-origin'); self.send_header('X-Frame-Options','DENY')
   self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; frame-src https://www.youtube-nocookie.com https://www.youtube.com "+" ".join("https://"+h for h in learning_resources.doc_hosts()))
   for k,v in (headers or {}).items(): self.send_header(k,v)
   self.end_headers(); self.wfile.write(data)
  except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
   self.close_connection=True

 def raw(self):
  limit=100000
  length=int(self.headers.get('Content-Length','0')); require(0<=length<=limit,'Request too large',413); return self.rfile.read(length)
 def user(self,c):
  cookie=SimpleCookie(self.headers.get('Cookie','')); token=cookie.get('session'); user=one(c,'SELECT u.id,u.name,u.email,u.role,u.skills,u.goal,u.language,u.supabase_uid FROM users u JOIN sessions s ON u.id=s.user_id WHERE s.token=? AND s.expires>?',(token.value,int(time.time()))) if token else None
  if user and cloud_auth_enabled() and user['role']!='admin' and not user['supabase_uid']: return None
  if user: user.pop('supabase_uid',None)
  return user
 def session(self,c,uid,ttl=604800):
  token=secrets.token_urlsafe(32); c.execute('INSERT INTO sessions VALUES(?,?,?)',(token,uid,int(time.time())+ttl)); return 'session='+token+'; Path=/; HttpOnly; SameSite=Lax; Max-Age='+str(ttl)+('; Secure' if URL.startswith('https:') else '')
 def do_GET(self): self.handle_request('GET')
 def do_POST(self): self.handle_request('POST')
 def handle_request(self,method):
  path=urllib.parse.urlsplit(self.path).path.rstrip('/') or '/'
  self.route_name='core'
  try:
   if not path.startswith('/api/') and not path.startswith('/downloads/task-guide/'):
    require(method=='GET','Not found',404)
    files={'/app.js':('app.js','text/javascript'),'/style.css':('style.css','text/css'),'/logo.png':('logo.png','image/png'),'/brand-logo.png':('brand-logo.png','image/png')}; file,kind=files.get(path,('index.html','text/html')); return self.send_data(200,(BASE/'public'/file).read_bytes(),kind)
   if method=='POST':
    origin=self.headers.get('Origin'); require(origin_allowed(origin),'Invalid origin')
   raw=self.raw() if method=='POST' else b''
   with closing(db()) as c, c:
    result=self.route(c,method,path,raw)
   if isinstance(result,tuple): self.send_data(*result)
   else: self.send_data(200,result)
  except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError): self.close_connection=True
  except APIError as e: self.send_data(e.status,{'error':e.msg})
  except (ValueError,KeyError,TypeError,sqlite3.IntegrityError): self.send_data(400,{'error':'Invalid or duplicate request.'})
  except Exception as e: print(type(e).__name__,str(e),flush=True); self.send_data(500,{'error':'Unexpected server error.'})
 def route(self,c,m,path,raw):
  # These are exact, independently dispatched endpoints, before legacy routing.
  path=path.rstrip('/') or '/'
  if path=='/api/health':
   self.route_name='health'; require(m=='GET','Method not allowed',405)
   return {'version':VERSION,'instance':INSTANCE,'routeBuild':ROUTE_BUILD,'features':['public-task-guide','admin-settings','admin-emails','manual-payment-form']}
  if path.startswith('/api/task-guide/') or path.startswith('/downloads/task-guide/'):
   self.route_name='public-task-guide'; require(m=='GET','Method not allowed',405)
   if path.startswith('/api/task-guide/'):
    program_id=path[len('/api/task-guide/'):]
   else:
    program_id=path[len('/downloads/task-guide/'):].removesuffix('.pdf')
   program=P.get(program_id); require(program,'Unknown internship',404)
   return (200,documents.guide(BRAND,program,URL),'application/pdf',{'Content-Disposition':'attachment; filename="'+program['id']+'-task-guide.pdf"'})
  if path in ('/api/admin/settings','/api/admin/emails'):
   self.route_name='admin-settings' if path.endswith('/settings') else 'admin-emails'
   user=self.user(c); require(user,'Please sign in first',401); require(user['role']=='admin','Administrator access required',403)
   if path.endswith('/emails'):
    require(m=='GET','Method not allowed',405); return email_data(c)
   if m=='GET': return {'automation':automation_data(c)}
   require(m=='POST','Method not allowed',405)
   d=json.loads(raw or b'{}')
   for key in AUTOMATION_KEYS: require(isinstance(d.get(key),bool),'Invalid automation setting',400)
   for key in AUTOMATION_KEYS: c.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(key,str(d[key]).lower()))
   return {'ok':True,'automation':automation_data(c)}
  return self.core_route(c,m,path,raw)
 def core_route(self,c,m,path,raw):
  if path in ('/api/payment','/api/youpi-webhook','/api/payment-issue','/api/admin/reconcile'):
   raise APIError(410,'Online checkout and in-app payment submissions have been retired. Use the certificate payment Google Form and administrator verification.')
  d=json.loads(raw or b'{}'); u=self.user(c)
  if path=='/api/learning' and m=='GET': return {'resources':learning_resources.catalog(c)}
  if path=='/api/config' and m=='GET': return {'version':VERSION,'brand':BRAND,'programs':PROGRAMS,'resources':{s:[{'title':a,'url':b,'type':t} for a,b,t in r] for s,r in RESOURCES.items()},'skills':list(RESOURCES),'paymentMode':'manual','paymentFormUrl':PAYMENT_FORM_URL,'authProvider':'supabase' if cloud_auth_enabled() else 'local','autoApplications':setting(c,'AUTO_APPROVE_APPLICATIONS'),'autoTasks':setting(c,'AUTO_APPROVE_TASKS')}
  if path=='/api/register' and m=='POST':
   email=d['email'].strip().lower(); name=d['name'].strip(); password=d['password']; require(1<=len(name)<=80 and re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) and 10<=len(password)<=128,'Enter a valid name, email and password (10+ characters).',400)
   if cloud_auth_enabled():
    require(not one(c,"SELECT id FROM users WHERE email=? AND role='admin'",(email,)),'Cannot register this email.',409)
    supabase_auth('signup',{'email':email,'password':password,'data':{'full_name':name}})
    return (201,{'ok':True,'confirmationRequired':True},'application/json',{})
   uid=c.execute('INSERT INTO users(name,email,password) VALUES(?,?,?)',(name,email,pw(password))).lastrowid; return (201,{'ok':True},'application/json',{'Set-Cookie':self.session(c,uid)})
  if path=='/api/login' and m=='POST':
   email=d['email'].strip().lower(); a=one(c,'SELECT * FROM users WHERE email=?',(email,)); password=d['password']; require(isinstance(password,str) and len(password)<=128,'Invalid credentials',401)
   if cloud_auth_enabled() and not (a and a['role']=='admin'):
    auth=supabase_auth('token?grant_type=password',{'email':email,'password':password}); uid=supabase_student(c,auth.get('access_token')); ttl=max(1,min(3600,int(auth.get('expires_in',3600)))); return (200,{'ok':True},'application/json',{'Set-Cookie':self.session(c,uid,ttl)})
   require(a and not a.get('supabase_uid') and hmac.compare_digest(a['password'],pw(password,a['password'].split(':')[0])),'Invalid email or password',401); return (200,{'ok':True},'application/json',{'Set-Cookie':self.session(c,a['id'])})
  if path=='/api/logout' and m=='POST':
   cookie=SimpleCookie(self.headers.get('Cookie','')); token=cookie.get('session');
   if token: c.execute('DELETE FROM sessions WHERE token=?',(token.value,))
   return (200,{'ok':True},'application/json',{'Set-Cookie':'session=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0'})
  if path=='/api/me' and m=='GET': return {'user':u,'enrollments':rows(c,'SELECT program,status FROM enrollments WHERE user_id=?',(u['id'],)) if u else []}
  if path.startswith('/api/verify/') and m=='GET' and path.endswith('/download'):
   cert_id=path.split('/')[-2]; cert=one(c,'SELECT * FROM certificates WHERE id=?',(cert_id,)); return certificate_response(cert)
  if path.startswith('/api/verify/') and m=='GET':
   cert=one(c,'SELECT id,student,program,issued,started,issuer,status FROM certificates WHERE id=?',(path.split('/')[-1],)); require(cert,'Certificate not found',404); return cert
  require(u,'Please sign in first',401); uid=u['id']; admin=u['role']=='admin'
  if path=='/api/dashboard' and m=='GET':
   enroll=rows(c,'SELECT * FROM enrollments WHERE user_id=?',(uid,))
   for e in enroll:
    e['submissions']=rows(c,'SELECT * FROM submissions WHERE enrollment=?',(e['id'],)); e['eligible']=eligible(c,e); e['paid']=paid(c,e); e['payments']=rows(c,'SELECT id,status FROM payments WHERE enrollment=? ORDER BY created DESC',(e['id'],))
   for e in enroll:
    e.pop('fee',None); e['paymentIssues']=rows(c,'SELECT id,status,created,resolved_at FROM payment_issues WHERE enrollment=? ORDER BY id DESC',(e['id'],))
   return {'enrollments':enroll,'certificates':rows(c,'SELECT c.* FROM certificates c JOIN enrollments e ON c.enrollment=e.id WHERE e.user_id=?',(uid,)),'progress':[x['skill'] for x in rows(c,'SELECT skill FROM progress WHERE user_id=?',(uid,))]}
  if path=='/api/profile' and m=='POST':
   skills=d.get('skills',[]); require(isinstance(skills,list) and all(s in RESOURCES for s in skills),'Invalid skills',400); c.execute('UPDATE users SET skills=?,goal=?,language=? WHERE id=?',(json.dumps(skills),str(d.get('goal',''))[:100],str(d.get('language','English'))[:30],uid)); return {'ok':True}
  if path=='/api/apply' and m=='POST':
   require(d['program'] in P,'Unknown program',400); auto=setting(c,'AUTO_APPROVE_APPLICATIONS'); stamp=now()
   created=c.execute('INSERT OR IGNORE INTO enrollments(user_id,program,created,fee,status,approved) VALUES(?,?,?,?,?,?)',(uid,d['program'],stamp,FEE,'approved' if auto else 'pending',stamp if auto else None))
   e=one(c,'SELECT id,status FROM enrollments WHERE user_id=? AND program=?',(uid,d['program']))
   if created.rowcount==1 and e['status']=='approved':application_approved(c,e['id'])
   return {'ok':True,'status':e['status'],'alreadyApplied':created.rowcount==0,'enrollment':e['id']}
  if path=='/api/progress' and m=='POST':
   require(d['skill'] in RESOURCES,'Unknown skill',400)
   if d.get('done'): c.execute('INSERT OR IGNORE INTO progress VALUES(?,?)',(uid,d['skill']))
   else: c.execute('DELETE FROM progress WHERE user_id=? AND skill=?',(uid,d['skill']))
   return {'ok':True}
  if path=='/api/roadmap' and m=='GET':
   known=set(json.loads(u['skills'])); enroll=rows(c,'SELECT program FROM enrollments WHERE user_id=?',(uid,)); target=next((p for p in PROGRAMS if p['title'].lower()==u['goal'].lower()),P[enroll[0]['program']] if enroll else P['web']); need=[s for s in target['skills'] if s not in known]; fp=hashlib.sha256(json.dumps([u['skills'],u['goal'],u['language'],target['id'],bool(os.getenv('GEMINI_API_KEY')),os.getenv('GEMINI_MODEL','')]).encode()).hexdigest(); cached=one(c,'SELECT * FROM roadmaps WHERE user_id=? AND fingerprint=?',(uid,fp)); mode='Skill-based'; reason={s:'Build a foundation for '+target['title'] for s in need}
   if cached: result=json.loads(cached['content']); need=result['skills']; reason.update(result['reasons']); mode=result['mode']
   elif need and os.getenv('GEMINI_API_KEY') and os.getenv('GEMINI_MODEL'):
    try:
     prompt='Return JSON {"skills": [skill names], "reasons": {skill: short reason}}. Order only this exact skill list: '+json.dumps(need)+'. Goal: '+target['title']+'. Language preference: '+('Tamil' if u['language']=='Tamil' else 'English')+'. Do not include URLs.'
     res=http_json('https://generativelanguage.googleapis.com/v1beta/models/'+urllib.parse.quote(os.environ['GEMINI_MODEL'],safe='')+':generateContent',{'contents':[{'parts':[{'text':prompt}]}],'generationConfig':{'responseMimeType':'application/json'}},{'x-goog-api-key':os.environ['GEMINI_API_KEY']}); out=json.loads(res['candidates'][0]['content']['parts'][0]['text']); require(set(out['skills'])==set(need) and len(out['skills'])==len(need),'Invalid AI result',502); need=out['skills']; reason.update({s:str(out['reasons'].get(s,''))[:300] for s in need}); mode='Gemini-assisted'
    except Exception: pass
    c.execute('INSERT OR REPLACE INTO roadmaps VALUES(?,?,?)',(uid,fp,json.dumps({'skills':need,'reasons':reason,'mode':mode})))
   return {'target':target['title'],'mode':mode,'modules':[{'skill':s,'reason':reason[s],'resources':[{'title':a,'url':b,'type':t} for a,b,t in RESOURCES[s]]+[r for r in learning_resources.catalog(c)[s] if r['type']=='YouTube']} for s in need]}
  if path.startswith('/api/offer/') and m=='GET':
   e=one(c,'SELECT * FROM enrollments WHERE id=? AND user_id=?',(int(path.split('/')[-1]),uid)); require(e and e['status']=='approved','Offer not available',404); return (200,documents.offer(BRAND,u['name'],u['email'],e,P[e['program']],URL,setting(c,'AUTO_APPROVE_TASKS'),documents.signature_path(os.getenv('CERTIFICATE_SIGNATURE_FILE',''),BASE)),'application/pdf',{'Content-Disposition':'attachment; filename="offer-letter.pdf"'})
  if path=='/api/submit' and m=='POST':
   e=one(c,'SELECT * FROM enrollments WHERE id=? AND user_id=?',(d['enrollment'],uid)); require(e and e['status']=='approved','Enrollment not approved'); task=int(d['task']); repo=urllib.parse.urlsplit(d['repo']); require(0<=task<len(P[e['program']]['tasks']) and repo.scheme=='https' and repo.hostname=='github.com' and len(repo.path.strip('/').split('/'))==2 and not repo.query and not repo.fragment and not repo.port and not repo.password and not repo.username and 10<=len(d['description'])<=2000,'Provide a GitHub repository and a project explanation.',400)
   old=one(c,'SELECT * FROM submissions WHERE enrollment=? AND task=?',(e['id'],task)); require(not old or old['status']=='changes','Task already submitted; wait for review.',409)
   canonical='https://github.com/'+repo.path.strip('/').removesuffix('.git'); require(re.fullmatch(r'https://github.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',canonical),'Enter a GitHub repository root URL.',400)
   duplicate=one(c,"SELECT id FROM submissions WHERE enrollment=? AND task<>? AND lower(rtrim(repo,'/'))=lower(?)",(e['id'],task,canonical));require(not duplicate,'Use a separate repository for each task.',409)
   stamp=int(time.time()); feedback=review_feedback(c,stamp); revision=secrets.token_hex(16)
   changed=c.execute("INSERT INTO submissions(enrollment,task,repo,description,status,feedback,approval_mode,submitted_at,next_check,revision) VALUES(?,?,?,?,'pending',?,'manual',?,?,?) ON CONFLICT(enrollment,task) DO UPDATE SET repo=excluded.repo,description=excluded.description,status='pending',score=NULL,feedback=excluded.feedback,approval_mode='manual',submitted_at=excluded.submitted_at,next_check=excluded.next_check,revision=excluded.revision WHERE submissions.status='changes'",(e['id'],task,canonical,d['description'],feedback,stamp,stamp+REVIEW_SECONDS,revision));require(changed.rowcount==1,'Task already submitted; wait for review.',409)
   return {'ok':True,'status':'pending','feedback':feedback,'reviewAfter':stamp+REVIEW_SECONDS}
  if path=='/api/recheck-submission' and m=='POST':
   sub=one(c,"SELECT s.*,e.user_id,e.status AS enrollment_status FROM submissions s JOIN enrollments e ON e.id=s.enrollment WHERE s.id=?",(d['id'],)); require(sub and (admin or sub['user_id']==uid),'Submission not found',404); require(sub['status']=='pending' and sub['enrollment_status']=='approved','Only pending approved-enrollment submissions can be rechecked',409)
   return evaluate_due(c,sub)
  if path=='/api/certificate' and m=='POST':
   e=one(c,'SELECT * FROM enrollments WHERE id=? AND user_id=?',(d['enrollment'],uid)); require(e and eligible(c,e) and paid(c,e),'Complete three approved tasks and certificate verification first.'); cert=one(c,'SELECT * FROM certificates WHERE enrollment=?',(e['id'],));
   if cert and cert['status']!='valid': return cert
   milestones(c,e['id'])
   if cert: return cert
   id='NAVO-'+secrets.token_urlsafe(18); c.execute('INSERT INTO certificates VALUES(?,?,?,?,?,?,?,?)',(id,e['id'],u['name'],P[e['program']]['title'],now(),e['approved'],BRAND,'valid')); return {'id':id,'enrollment':e['id']}
  if path.startswith('/api/certificate/') and m=='GET':
   cert=one(c,'SELECT c.* FROM certificates c JOIN enrollments e ON c.enrollment=e.id WHERE c.id=? AND e.user_id=?',(path.split('/')[-1],uid)); return certificate_response(cert)
  require(path=='/api/admin' or path.startswith('/api/admin/'),'Not found',404)
  require(admin,'Administrator access required')
  if path.startswith('/api/admin/payment-issue/') and path.endswith('/screenshot') and m=='GET':
   issue=one(c,'SELECT screenshot FROM payment_issues WHERE id=?',(int(path.split('/')[-2]),)); require(issue,'Screenshot not found',404)
   return (200,issue['screenshot'],'image/jpeg',{'Content-Disposition':'inline; filename="payment-evidence.jpg"','X-Robots-Tag':'noindex, nofollow, noarchive'})
  if path=='/api/admin/payment-issue-reject' and m=='POST':
   result=c.execute("UPDATE payment_issues SET status='rejected',resolved_at=?,resolved_by=? WHERE id=? AND status='pending'",(now(),uid,d['id'])); require(result.rowcount==1,'Issue not pending',409); return {'ok':True}
  if path=='/api/admin/mark-paid' and m=='POST':
   require(d.get('confirmed') is True,'Confirm actual bank credit, amount and UTR first',400)
   utr=str(d.get('utr','')).strip(); require(re.fullmatch(r'[0-9]{12}',utr),'Enter a valid 12-digit bank UTR',400)
   note=str(d.get('note','')).strip(); require(1<=len(note)<=1000,'Enter a verification note (1–1000 characters)',400)
   c.execute('BEGIN IMMEDIATE')
   e=one(c,'SELECT * FROM enrollments WHERE id=?',(d['enrollment'],)); require(e and eligible(c,e) and e['fee']>0,'Student must complete the required tasks and await payment verification',409)
   require(not paid(c,e),'Certificate payment is already confirmed',409)
   match=one(c,'SELECT * FROM payments WHERE utr=?',(utr,))
   require(not match or (match['enrollment']==e['id'] and match['amount']==e['fee']),'UPI reference already used for another payment',409)
   pid=match['id'] if match else 'MAN-'+secrets.token_urlsafe(18)
   if match: c.execute("UPDATE payments SET status='reconciled' WHERE id=?",(pid,))
   else: c.execute("INSERT INTO payments(id,enrollment,amount,status,utr,created) VALUES(?,?,?,'reconciled',?,?)",(pid,e['id'],e['fee'],utr,now()))
   c.execute('INSERT INTO manual_payment_audit VALUES(?,?,?,?,?,?,?)',(pid,e['id'],uid,utr,e['fee'],note,now()))
   c.execute("UPDATE payment_issues SET status='resolved',resolved_at=?,resolved_by=? WHERE enrollment=? AND status='pending'",(now(),uid,e['id']))
   milestones(c,e['id']); return {'ok':True,'payment':pid,'enrollment':e['id']}
  if path=='/api/admin/email-retry' and m=='POST':
   require(notifications.enabled(),'Configure Brevo before retrying.',503); changed=c.execute("UPDATE email_outbox SET status='pending',attempts=0,next_attempt=0 WHERE id=? AND kind IN ('application_approved','certificate_unlocked') AND status IN ('failed','pending')",(d['id'],));require(changed.rowcount==1,'Email is not queued or failed',409);return {'ok':True}
  if path=='/api/admin' and m=='GET':
   applications=rows(c,'SELECT e.*,u.name,u.email FROM enrollments e JOIN users u ON e.user_id=u.id ORDER BY e.id DESC')
   for e in applications: e['eligible']=eligible(c,e); e['paid']=paid(c,e)
   return {'applications':applications,'paymentIssues':rows(c,'SELECT i.id,i.enrollment,i.name,i.email,i.comments,i.status,i.created,i.resolved_at,i.resolved_by,e.program,e.fee FROM payment_issues i JOIN enrollments e ON e.id=i.enrollment ORDER BY i.id DESC'),'manualPaymentAudit':rows(c,'SELECT a.*,u.name AS admin_name FROM manual_payment_audit a JOIN users u ON u.id=a.admin_id ORDER BY a.created DESC'),'submissions':rows(c,'SELECT s.*,e.program,u.name,u.email,e.user_id FROM submissions s JOIN enrollments e ON s.enrollment=e.id JOIN users u ON e.user_id=u.id ORDER BY s.id DESC'),'payments':rows(c,'SELECT p.id,p.enrollment,p.amount,p.status,p.utr,p.created,u.name FROM payments p JOIN enrollments e ON p.enrollment=e.id JOIN users u ON e.user_id=u.id'),'certificates':rows(c,'SELECT * FROM certificates'),'resources':rows(c,'SELECT * FROM discovered'),'automation':automation_data(c),**email_data(c)}
  if path=='/api/admin/application' and m=='POST':
   require(d['status'] in ('approved','rejected'),'Invalid status',400); changed=c.execute("UPDATE enrollments SET status=?,approved=? WHERE id=? AND status='pending'",(d['status'],now() if d['status']=='approved' else None,d['id']))
   require(changed.rowcount==1,'Application is no longer pending',409)
   if d['status']=='approved':application_approved(c,d['id'])
   return {'ok':True}
  if path=='/api/admin/review' and m=='POST':
   score=int(d['score']); status=d['status']; require(0<=score<=100 and status in ('accepted','changes') and (status!='accepted' or score>=60),'Invalid review',400); sub=one(c,'SELECT * FROM submissions WHERE id=?',(d['id'],));require(sub and (sub['status']=='pending' or sub['approval_mode']=='automatic'),'Review not available',409);require(not one(c,'SELECT id FROM certificates WHERE enrollment=?',(sub['enrollment'],)),'Certificate already issued; revoke separately if necessary',409);c.execute("UPDATE submissions SET status=?,score=?,feedback=?,approval_mode='manual' WHERE id=?",(status,score,str(d.get('feedback',''))[:2000],d['id'])); milestones(c,sub['enrollment']); return {'ok':True}
  if path=='/api/admin/revoke' and m=='POST': c.execute("UPDATE certificates SET status='revoked' WHERE id=?",(d['id'],)); return {'ok':True}
  if path=='/api/admin/discover' and m=='POST':
   require(d['skill'] in RESOURCES and os.getenv('YOUTUBE_API_KEY'),'Configure YouTube API key and select a skill',400)
   for item in learning_resources.discover(d['skill'],http_json): learning_resources.store(c,d['skill'],item)
   return {'ok':True}
  if path=='/api/admin/resource' and m=='POST':
   require(d['status'] in ('approved','rejected'),'Invalid resource status',400); c.execute('UPDATE discovered SET status=? WHERE id=?',(d['status'],d['id'])); return {'ok':True}
  raise APIError(404,'Not found')
def startup_route_check(listener):
 """Probe the actual bound HTTP listener, without proxies or real provider calls."""
 host,port=listener.server_address[:2]
 target='127.0.0.1' if host in ('0.0.0.0','') else host
 def probe(path,status=200,route=None,token=None,pdf=False):
  # Direct TCP HTTP; no proxy resolution, redirect following or system browser.
  conn=HTTPConnection(target,port,timeout=15)
  try:
   conn.request('GET',path,headers={'Cache-Control':'no-cache',**({'Cookie':'session='+token} if token else {})})
   response=conn.getresponse(); body=response.read()
   instance=response.getheader('X-Internforu-Instance'); actual_route=response.getheader('X-Internforu-Route')
   if response.status!=status or instance!=INSTANCE or actual_route!=route:
    # Do not print response bodies or sensitive credentials from unknown listeners.
    raise RuntimeError(f'{path}: expected HTTP {status}, route {route}; received HTTP {response.status}, route {actual_route}, instance {instance}; target {target}:{port}. Response did not match this server. Try --port 8765 and check Windows port ownership.')
   if pdf:
    if not body.startswith(b'%PDF') or response.getheader('Content-Type','').split(';')[0]!='application/pdf': raise RuntimeError(path+': not a PDF')
    return None
   return json.loads(body)
  finally: conn.close()
 probe('/api/health',route='health')
 probe('/api/task-guide/web',route='public-task-guide',pdf=True)
 probe('/downloads/task-guide/web.pdf',route='public-task-guide',pdf=True)
 probe('/api/admin/settings',401,'admin-settings'); probe('/api/admin/emails',401,'admin-emails')
 with closing(db()) as c,c:
  admin=one(c,"SELECT id FROM users WHERE role='admin' LIMIT 1")
  token=secrets.token_urlsafe(32) if admin else None
  if token: c.execute('INSERT INTO sessions VALUES(?,?,?)',(token,admin['id'],int(time.time())+60))
 if token:
  try:
   settings=probe('/api/admin/settings',route='admin-settings',token=token)
   emails=probe('/api/admin/emails',route='admin-emails',token=token)
   if not all(isinstance(settings.get('automation',{}).get(k),bool) for k in AUTOMATION_KEYS): raise RuntimeError('Admin settings schema invalid')
   if not isinstance(emails.get('emails'),list) or not isinstance(emails.get('mailEnabled'),bool): raise RuntimeError('Admin email schema invalid')
  finally:
   with closing(db()) as c,c: c.execute('DELETE FROM sessions WHERE token=?',(token,))
 return 'public PDF (both URLs), admin authorization, '+('authenticated settings and emails' if token else 'admin data check skipped (no admin account)')

if __name__=='__main__':
 parser=argparse.ArgumentParser(description='InternNavo local server')
 parser.add_argument('--port',type=int,help='Override PORT from .env for this run')
 args=parser.parse_args()
 if 'v=081-navo' not in (BASE/'public/index.html').read_text(encoding='utf-8') or "Expected InternNavo 0.8.1" not in (BASE/'public/app.js').read_text(encoding='utf-8'):
  raise SystemExit('Frontend/server version mismatch: install the full InternNavo 0.8.1 upgrade in this project folder.')
 host=os.getenv('HOST','127.0.0.1'); port=args.port if args.port is not None else int(os.getenv('PORT','8000'))
 if not 1<=port<=65535: parser.error('port must be between 1 and 65535')
 # Keep local verification links and POST origin validation on the actual listener.
 # Preserve a configured public HTTPS domain, even when changing the internal port.
 parsed=urllib.parse.urlsplit(URL)
 if parsed.scheme=='http' and parsed.hostname in ('localhost','127.0.0.1'):
  URL=f'http://{parsed.hostname}:{port}'
 try: http=ExclusiveHTTPServer((host,port),Handler)
 except OSError as exc: raise SystemExit(f'Cannot exclusively bind {host}:{port}: {exc}. Check Windows listeners or run server.py --port 8765. No database changes were made by this startup.')
 with http:
  init()
  startup_configuration()
  worker=threading.Thread(target=http.serve_forever,daemon=True);worker.start()
  stop=None; review_stop=None
  try:
   print(f'Checking {BRAND} v{VERSION} HTTP routes (instance {INSTANCE})...',flush=True)
   result=startup_route_check(http)
   print(f'ROUTE SELF-CHECK PASSED: {result}',flush=True)
   stop=notifications.start(db,BRAND); review_stop=start_review_worker()
   print(f'{BRAND} v{VERSION} running at http://{host}:{port}\nSource: {Path(__file__).resolve()}\nDatabase: {DB.resolve()}\nRoute build: {ROUTE_BUILD}\nInstance: {INSTANCE}',flush=True)
   while worker.is_alive(): worker.join(.5)
  except KeyboardInterrupt: pass
  except Exception as exc: raise SystemExit(f'ROUTE SELF-CHECK FAILED: {exc}')
  finally:
   if stop: stop.set()
   if review_stop: review_stop.set()
   http.shutdown();worker.join()
