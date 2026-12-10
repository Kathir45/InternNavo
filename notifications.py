"""Durable milestone outbox. Single server process worker, retries with backoff."""
import os,time,threading,urllib.request,urllib.error,json,sqlite3
from config_loader import present
from contextlib import closing
from datetime import datetime,timezone
from email_templates import render, plain
from learning_resources import expire

def enabled():return present(os.getenv('BREVO_API_KEY')) and present(os.getenv('BREVO_SENDER_EMAIL'))
def safe_error(exc):
 if isinstance(exc,urllib.error.HTTPError):
  code=exc.code; exc.close()
  hint={400:'Check verified sender and recipient addresses, and transactional activation.',401:'Check API key and authorized IP settings.',403:'Check transactional activation, API key permissions and authorized IP settings.',429:'Rate or daily quota limit; retry later.'}.get(code,'Check Brevo transactional logs and service availability.')
  return f'Brevo HTTP {code}. {hint}'
 if isinstance(exc,OSError):return 'Brevo connection failed. Check network access and HTTPS configuration.'
 return 'Brevo response could not be confirmed. Check transactional logs before retrying.'
def send(message,brand):
 body={'sender':{'name':brand,'email':os.environ['BREVO_SENDER_EMAIL'].strip()},'to':[{'email':message['recipient']}],'subject':message['subject'],'textContent':plain(message),'htmlContent':render(message,brand)}
 req=urllib.request.Request('https://api.brevo.com/v3/smtp/email',data=json.dumps(body).encode(),headers={'api-key':os.environ['BREVO_API_KEY'].strip(),'Content-Type':'application/json','accept':'application/json'})
 with urllib.request.urlopen(req,timeout=15) as res:
  mid=json.load(res).get('messageId','')
  if not mid:raise ValueError('Missing provider message ID')
  return mid
def worker(db,brand,stop):
 next_cleanup=0
 while not stop.is_set():
  if time.time()>=next_cleanup:
   try:
    with closing(db()) as c, c: expire(c)
   except sqlite3.Error: pass
   next_cleanup=time.time()+3600
  if enabled():
   try:
    with closing(db()) as c:
     row=c.execute("SELECT * FROM email_outbox WHERE status='pending' AND kind IN ('application_approved','certificate_unlocked') AND next_attempt<=? ORDER BY id LIMIT 1",(int(time.time()),)).fetchone()
     if row:
      # Claim before sending. Ambiguous failures can still cause duplicate delivery on retry.
      with c:
       claimed=c.execute("UPDATE email_outbox SET status='sending' WHERE id=? AND status='pending'",(row['id'],)).rowcount
      if claimed:
       try:
        mid=send(dict(row),brand)
        with c:c.execute("UPDATE email_outbox SET status='sent',provider_id=?,last_error='' WHERE id=?",(mid,row['id']))
        print(f"Email #{row['id']} ({row['kind']}): accepted by Brevo",flush=True)
       except Exception as exc:
        error=safe_error(exc)
        print(f"Email #{row['id']} ({row['kind']}): {error}",flush=True)
        tries=row['attempts']+1
        with c:c.execute("UPDATE email_outbox SET status=?,attempts=?,next_attempt=?,last_error=? WHERE id=?",('failed' if tries>=8 else 'pending',tries,int(time.time())+min(86400,60*2**tries),error,row['id']))
   except sqlite3.Error as exc:
    print(f"Email worker database error: {type(exc).__name__}; retrying.",flush=True)
  stop.wait(3)
def start(db,brand):
 print('Email worker: '+('enabled (Brevo credentials present)' if enabled() else 'paused (Brevo credentials missing)'),flush=True)
 stop=threading.Event();threading.Thread(target=worker,args=(db,brand,stop),daemon=True).start();return stop
