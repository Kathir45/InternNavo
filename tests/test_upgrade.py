import os,sys,tempfile,unittest,json,time,threading
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server as s
class Upgrade(unittest.TestCase):
 def test_auto_and_milestones(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(s,'DB',Path(tmp)/'test.sqlite'),patch.object(s,'FEE',0),patch.dict(os.environ,{'AUTO_APPROVE_APPLICATIONS':'true','AUTO_APPROVE_TASKS':'true'}):
   s.init();c=s.db();self.addCleanup(c.close); uid=c.execute('INSERT INTO users(name,email,password) VALUES(?,?,?)',('Sample','sample@example.test','unused')).lastrowid
   h=object.__new__(s.Handler);h.user=lambda c:{'id':uid,'role':'student','name':'Sample','email':'sample@example.test'}
   def call(path,d=None):return h.route(c,'GET' if d is None else 'POST','/api/'+path,json.dumps(d or {}).encode())
   self.assertEqual(call('apply',{'program':'web'})['status'],'approved');eid=s.one(c,'SELECT id FROM enrollments')['id']
   self.assertTrue(call(f'offer/{eid}')[1].startswith(b'%PDF'));self.assertTrue(call('task-guide/web')[1].startswith(b'%PDF'))
   def submit(i,repo):return call('submit',{'enrollment':eid,'task':i,'repo':repo,'description':'My project implementation and test results.'})
   with patch.object(s,'repo_check',return_value=False):self.assertEqual(submit(4,'https://github.com/test/pending')['status'],'pending')
   with patch.object(s,'repo_check',return_value=True):
    self.assertEqual(submit(0,'https://github.com/test/first')['status'],'pending');self.assertEqual(c.execute('SELECT count(*) FROM email_outbox').fetchone()[0],1)
    with self.assertRaises(s.APIError):submit(1,'https://github.com/Test/first.git')
    submit(1,'https://github.com/test/second');self.assertEqual(c.execute('SELECT count(*) FROM email_outbox').fetchone()[0],1)
    submit(2,'https://github.com/test/third');self.assertEqual(c.execute('SELECT count(*) FROM email_outbox').fetchone()[0],1)
    for sub in s.rows(c,'SELECT * FROM submissions WHERE task IN (0,1,2)'):
     self.assertEqual(s.evaluate_due(c,sub,sub['submitted_at']+s.REVIEW_SECONDS)['status'],'accepted')
    self.assertEqual(c.execute('SELECT count(*) FROM email_outbox').fetchone()[0],2)
    submit(3,'https://github.com/test/fourth');self.assertEqual(c.execute('SELECT count(*) FROM email_outbox').fetchone()[0],2)
   self.assertEqual({r[0] for r in c.execute('SELECT kind FROM email_outbox')},{'application_approved','certificate_unlocked'});self.assertTrue(call('certificate',{'enrollment':eid})['id']);c.commit()
   self.assertIsNone(s.one(c,'SELECT score FROM submissions WHERE task=0')['score'])
   # Check durable queue sends mocked provider responses without real messages.
   with patch.object(s.notifications,'enabled',return_value=True),patch.object(s.notifications,'send',return_value='mock-id'):
    stop=s.notifications.start(s.db,'Test');deadline=time.time()+8
    while time.time()<deadline and c.execute("SELECT count(*) FROM email_outbox WHERE status='sent'").fetchone()[0]!=2:time.sleep(.1)
    stop.set();self.assertEqual(c.execute("SELECT count(*) FROM email_outbox WHERE status='sent'").fetchone()[0],2)
 def test_all_pdf_guides(self):
  for p in s.PROGRAMS:self.assertTrue(s.documents.guide('InternNavo',p,'https://example.test').startswith(b'%PDF'))
