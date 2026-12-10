import json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server as s
class V061(unittest.TestCase):
 def test_application_notifications_and_catalogue_status(self):
  with tempfile.TemporaryDirectory() as tmp, patch.object(s,'DB',Path(tmp)/'db.sqlite'),patch.dict(os.environ,{'AUTO_APPROVE_APPLICATIONS':'true'}):
   s.init()
   with s.db() as c:
    uid=c.execute("INSERT INTO users(name,email,password) VALUES('Learner','student@example.test','unused')").lastrowid
    other=c.execute("INSERT INTO users(name,email,password) VALUES('Other','other@example.test','unused')").lastrowid
    h=object.__new__(s.Handler);h.user=lambda c:{'id':uid,'role':'student'}
    def call(path,d=None):return h.route(c,'GET' if d is None else 'POST','/api/'+path,json.dumps(d or {}).encode())
    self.assertEqual(call('apply',{'program':'web'})['status'],'approved')
    self.assertTrue(call('apply',{'program':'web'})['alreadyApplied'])
    self.assertEqual(call('me')['enrollments'],[{'program':'web','status':'approved'}])
    email=s.one(c,'SELECT * FROM email_outbox');self.assertEqual(email['kind'],'application_approved');self.assertEqual(email['recipient'],'student@example.test');self.assertIn('Web Development',email['subject'])
    c.execute("INSERT INTO settings VALUES('AUTO_APPROVE_APPLICATIONS','false')")
    self.assertEqual(call('apply',{'program':'python'})['status'],'pending')
    self.assertEqual(call('apply',{'program':'java'})['status'],'pending')
    self.assertEqual(c.execute('SELECT count(*) FROM email_outbox').fetchone()[0],1)
    pending=s.one(c,"SELECT id FROM enrollments WHERE program='python'")['id']; rejected=s.one(c,"SELECT id FROM enrollments WHERE program='java'")['id']
    h.user=lambda c:{'id':other,'role':'student'};self.assertEqual(call('me')['enrollments'],[])
    h.user=lambda c:{'id':other,'role':'admin'};call('admin/application',{'id':pending,'status':'approved'});call('admin/application',{'id':rejected,'status':'rejected'})
    with self.assertRaises(s.APIError):call('admin/application',{'id':pending,'status':'approved'})
    self.assertEqual(c.execute('SELECT count(*) FROM email_outbox').fetchone()[0],2)
    c.execute("INSERT INTO email_outbox(enrollment,kind,recipient,subject,body) VALUES(?,'tasks_complete','student@example.test','obsolete','obsolete')",(pending,))
   s.init()
   with s.db() as c:
    self.assertEqual(s.one(c,"SELECT status FROM email_outbox WHERE kind='tasks_complete'")['status'],'cancelled')
    self.assertEqual(c.execute("SELECT count(*) FROM email_outbox WHERE kind='application_approved'").fetchone()[0],2)
