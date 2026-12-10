import io,json,os,sys,tempfile,time,unittest,urllib.error
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server as s
class V05(unittest.TestCase):
 def response(self,data):return io.BytesIO(json.dumps(data).encode())
 def test_repository_checks(self):
  url='https://github.com/example/project'
  with patch.object(s.urllib.request,'urlopen',side_effect=[self.response({'private':False,'disabled':False,'size':0}),self.response([{'name':'index.html'}])]):self.assertTrue(s.repo_check(url)[0])
  with patch.object(s.urllib.request,'urlopen',return_value=self.response({'private':True,'size':1})):self.assertFalse(s.repo_check(url)[0])
  with patch.object(s.urllib.request,'urlopen',side_effect=urllib.error.HTTPError(url,403,'forbidden',{},None)):self.assertIn('rate limit',s.repo_check(url)[1])
  with patch.object(s.urllib.request,'urlopen',side_effect=[self.response({'private':False,'size':0}),self.response([])]):self.assertFalse(s.repo_check(url)[0])
 def test_pending_recheck_and_migration(self):
  with tempfile.TemporaryDirectory() as temp,patch.object(s,'DB',Path(temp)/'test.sqlite'),patch.dict(os.environ,{'AUTO_APPROVE_TASKS':'true','AUTO_APPROVE_APPLICATIONS':'true'}):
   s.init()
   with s.db() as c:
    uid=c.execute("INSERT INTO users(name,email,password) VALUES('Student','student@example.test','unused')").lastrowid
    other=c.execute("INSERT INTO users(name,email,password) VALUES('Student','other@example.test','unused')").lastrowid
    eid=c.execute("INSERT INTO enrollments(user_id,program,status,created,approved,fee) VALUES(?,'web','approved','2026-01-01','2026-01-01',0)",(uid,)).lastrowid
    for task in (0,1):c.execute("INSERT INTO submissions(enrollment,task,repo,description,status,approval_mode) VALUES(?,?,?,'A project explanation','accepted','automatic')",(eid,task,'https://github.com/example/project'+str(task)))
    sub=c.execute("INSERT INTO submissions(enrollment,task,repo,description) VALUES(?,2,'https://github.com/example/project2','A project explanation')",(eid,)).lastrowid
    c.execute('UPDATE submissions SET submitted_at=?,revision=?,next_check=? WHERE id=?',(int(time.time())-s.REVIEW_SECONDS,'test-revision',int(time.time()),sub))
    h=object.__new__(s.Handler);h.user=lambda c:{'id':other,'role':'student'}
    call=lambda:h.route(c,'POST','/api/recheck-submission',json.dumps({'id':sub}).encode())
    with self.assertRaises(s.APIError):call()
    h.user=lambda c:{'id':uid,'role':'student'}
    with patch.object(s,'repo_check',return_value=(False,'GitHub HTTP 429')):self.assertIn('429',call()['feedback'])
    with patch.object(s,'repo_check',return_value=(True,'OK')):self.assertEqual(call()['status'],'accepted')
    self.assertEqual(c.execute('SELECT count(*) FROM email_outbox').fetchone()[0],1)
    with self.assertRaises(s.APIError):call()
    self.assertIn('last_error',{r[1] for r in c.execute('PRAGMA table_info(email_outbox)')})
 def test_brevo_diagnostics(self):
  e=urllib.error.HTTPError('https://api.brevo.com/v3/smtp/email',401,'secret should not be logged',{},None)
  self.assertIn('API key',s.notifications.safe_error(e));self.assertNotIn('secret',s.notifications.safe_error(e))
