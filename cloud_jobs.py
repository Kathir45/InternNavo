"""Bounded jobs for serverless requests. No detached threads or unbounded loops."""
import time
from contextlib import closing
import server as core

def email_once(enrollment=None,kind=None,email_id=None):
    if not core.notifications.enabled():return False
    now=int(time.time())
    with closing(core.db()) as c,c:
        if core.os.getenv('DATABASE_URL'):c.execute('BEGIN IMMEDIATE')
        # A crash during provider submission is ambiguous: do not automatically resend.
        c.execute("UPDATE email_outbox SET status='failed',last_error='Previous send interrupted; check Brevo logs before retry.' WHERE status='sending' AND next_attempt<=?",(now,))
        query="SELECT * FROM email_outbox WHERE status='pending' AND kind IN ('application_approved','certificate_unlocked') AND next_attempt<=?"
        args=[now]
        for col,value in (('enrollment',enrollment),('kind',kind),('id',email_id)):
            if value is not None:query+=' AND '+col+'=?';args.append(value)
        row=core.one(c,query+' ORDER BY id LIMIT 1',tuple(args))
        if not row:return False
        if not c.execute("UPDATE email_outbox SET status='sending',next_attempt=? WHERE id=? AND status='pending'",(now+600,row['id'])).rowcount:return False
    try:
        mid=core.notifications.send(row,core.BRAND)
    except Exception as exc:
        tries=row['attempts']+1
        with closing(core.db()) as c,c:
            c.execute("UPDATE email_outbox SET status=?,attempts=?,next_attempt=?,last_error=? WHERE id=? AND status='sending'",('failed' if tries>=8 else 'pending',tries,int(time.time())+min(86400,60*2**tries),core.notifications.safe_error(exc),row['id']))
        return False
    with closing(core.db()) as c,c:
        c.execute("UPDATE email_outbox SET status='sent',provider_id=?,last_error='' WHERE id=? AND status='sending'",(mid,row['id']))
    return True

def maintenance():
    # Short batches; repeat calls safely via authenticated scheduler.
    core.process_due_reviews(limit=2)
    with closing(core.db()) as c,c:
        if core.os.getenv('DATABASE_URL'):c.execute('BEGIN IMMEDIATE')
        core.recover_unlock_emails(c)
        core.learning_resources.expire(c)
        c.execute('DELETE FROM sessions WHERE expires<=?',(int(time.time()),))
    return {'ok':True,'emailsSent':sum(int(email_once()) for _ in range(2))}
