"""Vercel FastAPI entry point. Reuses the same authenticated application routes."""
import os, hmac, json, sqlite3, logging, time, urllib.parse, traceback
from contextlib import closing
from fastapi import FastAPI, Request
from fastapi.responses import Response, JSONResponse
from starlette.concurrency import run_in_threadpool
app = FastAPI(title='InternNavo', docs_url=None, redoc_url=None, openapi_url=None)
log = logging.getLogger('internnavo')
BUILD = '0.8.1'
STARTUP_ERROR = None
core = None
try:
    import server as core
    import cloud_jobs
except Exception as exc:
    # Do not expose arbitrary exception messages: they may include credentials.
    if isinstance(exc, ValueError) and str(exc) == 'CERTIFICATE_FEE_PAISE must be a nonnegative integer in paise.':
        STARTUP_ERROR = 'CERTIFICATE_FEE_PAISE must contain an integer in paise (no currency symbol or decimal).'
    elif isinstance(exc, ImportError):
        STARTUP_ERROR = 'Python dependency or application module could not be imported. Check requirements.txt and build logs.'
    else:
        STARTUP_ERROR = 'Application startup failed. Check Vercel runtime logs.'
    frames = ' > '.join(os.path.basename(f.filename)+':'+str(f.lineno) for f in traceback.extract_tb(exc.__traceback__))
    log.error('InternNavo startup failed: %s; %s; %s', type(exc).__name__, STARTUP_ERROR, frames)


class RouteContext:
    def __init__(self,headers): self.headers=headers; self.route_name='core'
    if STARTUP_ERROR is None:
        user=core.Handler.user
        session=core.Handler.session
        route=core.Handler.route
        core_route=core.Handler.core_route


def configured():
    if os.getenv('VERCEL')!='1':return
    if not os.getenv('DATABASE_URL'):raise core.APIError(503,'Database not configured. Set DATABASE_URL and run database setup.')
    url=urllib.parse.urlsplit(core.URL)
    if url.scheme!='https' or not url.hostname or url.username or url.password or url.path or url.query or url.fragment:
        raise core.APIError(503,'Configure APP_BASE_URL as your public HTTPS origin.')
    if not os.getenv('CERTIFICATE_FEE_PAISE') or core.FEE<=0:
        raise core.APIError(503,'Configure the actual certificate verification amount internally before enabling enrollments.')


def reply(result,route='core'):
    status,data,kind,headers=result if isinstance(result,tuple) else (200,result,'application/json',{})
    shared={'Cache-Control':'no-store','X-Internforu-Version':core.VERSION,'X-Internforu-Instance':core.INSTANCE,'X-Internforu-Route':route,'X-Content-Type-Options':'nosniff','Referrer-Policy':'strict-origin-when-cross-origin','X-Frame-Options':'DENY','Content-Security-Policy':"default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; frame-src https://www.youtube-nocookie.com https://www.youtube.com "+' '.join('https://'+h for h in core.learning_resources.doc_hosts())}
    shared.update(headers)
    if isinstance(data,(dict,list)):return JSONResponse(data,status_code=status,headers=shared)
    return Response(data,status_code=status,media_type=kind,headers=shared)


def error(status,msg):return reply((status,{'error':msg},'application/json',{}))


def dispatch(method,path,headers,raw):
    if STARTUP_ERROR is not None:
        return JSONResponse({'ok':False,'version':BUILD,'error':STARTUP_ERROR,'stage':'startup'},status_code=503,headers={'Cache-Control':'no-store'})
    ctx=RouteContext(headers)
    stage='configuration'
    try:
        if path=='/api/health' and method=='GET':
            return reply({'version':core.VERSION,'routeBuild':core.ROUTE_BUILD,'backend':'fastapi','databaseConfigured':bool(os.getenv('DATABASE_URL')),'feeConfigured':bool(os.getenv('CERTIFICATE_FEE_PAISE')) and core.FEE>0,'instance':core.INSTANCE},'health')
        if path in ('/api/payment','/api/youpi-webhook','/api/payment-issue','/api/admin/reconcile'):
            raise core.APIError(410,'Online checkout has been retired. Use the Google Form and administrator verification.')
        if path=='/api/cron/maintenance':
            secret=os.getenv('CRON_SECRET','')
            if method!='GET':raise core.APIError(405,'Method not allowed')
            if len(secret)<32 or not hmac.compare_digest(headers.get('Authorization',''),'Bearer '+secret):raise core.APIError(401,'Unauthorized')
            configured()
            return reply(cloud_jobs.maintenance(),'maintenance')
        if path=='/api/ready' and method=='GET':
            configured()
            stage='database_connect'
            with closing(core.db()) as c,c:
                stage='database_query'
                c.execute('SELECT 1 FROM settings LIMIT 1').fetchone()
            return reply({'ok':True,'version':core.VERSION,'database':'postgresql' if os.getenv('DATABASE_URL') else 'sqlite'},'ready')
        if path.startswith('/api/') or path.startswith('/downloads/task-guide/'):
            configured()
            if method=='POST':core.require(core.origin_allowed(headers.get('Origin')),'Invalid origin')
            stage='database_connect'
            with closing(core.db()) as c,c:
                stage='database_query'
                if os.getenv('DATABASE_URL') and (method=='POST' or path=='/api/roadmap'):c.execute('BEGIN IMMEDIATE')
                result=ctx.route(c,method,path,raw)
            # Send after commit, and only on actions that can create or retry emails.
            if method=='POST' and path in ('/api/apply','/api/admin/application','/api/admin/review','/api/admin/mark-paid','/api/admin/email-retry','/api/recheck-submission','/api/certificate'):
                try:
                    d=json.loads(raw or b'{}')
                    if path=='/api/admin/email-retry':cloud_jobs.email_once(email_id=d.get('id'))
                    elif path in ('/api/apply','/api/admin/application'):
                        eid=result.get('enrollment') if path=='/api/apply' else d.get('id')
                        if eid:cloud_jobs.email_once(enrollment=eid,kind='application_approved')
                    elif path in ('/api/admin/mark-paid','/api/certificate'):
                        cloud_jobs.email_once(enrollment=d.get('enrollment'),kind='certificate_unlocked')
                    else:cloud_jobs.email_once()
                except Exception as exc:log.warning('Email dispatch deferred: %s',type(exc).__name__)
            return reply(result,ctx.route_name)
        if method!='GET':raise core.APIError(405,'Method not allowed')
        files={'/app.js':('app.js','text/javascript'),'/style.css':('style.css','text/css'),'/logo.png':('logo.png','image/png'),'/brand-logo.png':('brand-logo.png','image/png')}
        # Never serve arbitrary source files, signature, or configuration.
        if path not in files and ('.' in path.rsplit('/',1)[-1] or path.startswith('/api')):raise core.APIError(404,'Not found')
        name,kind=files.get(path,('index.html','text/html'))
        return reply((200,(core.BASE/'public'/name).read_bytes(),kind,{}),'frontend')
    except core.APIError as exc:return error(exc.status,exc.msg)
    except (ValueError,KeyError,TypeError,sqlite3.IntegrityError):return error(400,'Invalid or duplicate request.')
    except Exception as exc:
        # Do not print DSNs, auth tokens or student data in cloud logs.
        cause=exc.__cause__ or exc
        sqlstate=getattr(cause,'sqlstate',None)
        # Only expose standardized SQLSTATE codes, never driver error text.
        code=sqlstate if isinstance(sqlstate,str) and len(sqlstate)==5 and sqlstate.isascii() and sqlstate.isalnum() else None
        frames=' > '.join(os.path.basename(f.filename)+':'+str(f.lineno) for f in traceback.extract_tb(exc.__traceback__))
        log.error('Request failed (%s/%s) at %s; stage=%s; SQLSTATE=%s; %s',type(exc).__name__,type(cause).__name__,ctx.route_name,stage,code or '-',frames)
        isdb=isinstance(exc,sqlite3.OperationalError)
        message='Database connection failed. Check DATABASE_URL and Supabase project status.' if isdb and stage=='database_connect' else ('Database query failed. Check that migration committed to the same Supabase project.' if isdb else 'Unexpected server error. Check runtime logs.')
        data={'error':message,'stage':stage,'version':BUILD}
        if code:data['sqlstate']=code
        return reply((503 if isdb else 500,data,'application/json',{}))

@app.api_route('/',methods=['GET','POST'])
@app.api_route('/{path:path}',methods=['GET','POST'])
async def gateway(request:Request,path:str=''):
    raw=b''
    if request.method=='POST':
        async for chunk in request.stream():
            raw+=chunk
            if len(raw)>100000:return JSONResponse({'error':'Request too large'},status_code=413)
    return await run_in_threadpool(dispatch,request.method,request.url.path.rstrip('/') or '/',request.headers,raw)
