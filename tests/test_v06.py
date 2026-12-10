import os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server as s
class V06(unittest.TestCase):
 def test_catalogue(self):
  self.assertEqual(s.BRAND,'InternNavo');self.assertEqual(len(s.PROGRAMS),15);self.assertEqual(len(s.P),15)
  for p in s.PROGRAMS:
   self.assertEqual(len(p['tasks']),5);self.assertEqual(len(p['taskDetails']),5)
   for d in p['taskDetails']:self.assertTrue(all(d.values()))
   for skill in p['skills']:
    self.assertIn(skill,s.RESOURCES);self.assertGreaterEqual(len(s.RESOURCES[skill]),3)
    self.assertTrue(all(url.startswith('https://') for _,url,_ in s.RESOURCES[skill]))
 def test_rebrand_preserves_records(self):
  with tempfile.TemporaryDirectory() as temp,patch.object(s,'DB',Path(temp)/'test.sqlite'):
   s.init()
   with s.db() as c:
    uid=c.execute("INSERT INTO users(name,email,password) VALUES('CLYNE Example','rebrand@example.test','unused')").lastrowid
    eid=c.execute("INSERT INTO enrollments(user_id,program,status,created,approved,fee) VALUES(?,'web','approved','2026-01-01','2026-01-01',0)",(uid,)).lastrowid
    c.execute("INSERT INTO certificates VALUES('CLY-historical',?,'Sample','Web Development','2026-01-02','2026-01-01','CLYNE Internships','valid')",(eid,))
    c.execute("INSERT INTO email_outbox(enrollment,kind,recipient,subject,body) VALUES(?,'tasks_complete','rebrand@example.test','test',?)",(eid,'Hello CLYNE Example,\n\nCLYNE Internships'))
   s.init();s.init()
   with s.db() as c:
    cert=s.one(c,'SELECT * FROM certificates');self.assertEqual(cert['issuer'],'InternNavo');self.assertEqual(cert['id'],'CLY-historical')
    self.assertEqual(s.one(c,'SELECT * FROM issuer_rebrand_history')['previous_issuer'],'CLYNE Internships')
    self.assertEqual(s.one(c,'SELECT * FROM email_outbox')['body'],'Hello CLYNE Example,\n\nInternNavo')
    self.assertEqual(s.one(c,'SELECT * FROM enrollments')['id'],eid)

 def test_internforu_migration(self):
  with tempfile.TemporaryDirectory() as temp,patch.object(s,'DB',Path(temp)/'test.sqlite'):
   s.init()
   with s.db() as c:
    uid=c.execute("INSERT INTO users(name,email,password) VALUES('Sample','navo@example.test','unused')").lastrowid
    eid=c.execute("INSERT INTO enrollments(user_id,program,status,created,approved,fee) VALUES(?,'web','approved','2026-01-01','2026-01-01',100)",(uid,)).lastrowid
    c.execute("INSERT INTO certificates VALUES('IFU-historical',?,'Sample','Web Development','2026-01-02','2026-01-01','internforu','valid')",(eid,))
    c.execute("INSERT INTO email_outbox(enrollment,kind,recipient,subject,body) VALUES(?,'application_approved','navo@example.test',?,?)",(eid,'Approved | internforu','Hello Sample,\n\nSign in to internforu and open My Internships.\n\ninternforu'))
   s.init();s.init()
   with s.db() as c:
    cert=s.one(c,'SELECT * FROM certificates');self.assertEqual(cert['issuer'],'InternNavo');self.assertEqual(cert['id'],'IFU-historical');self.assertEqual(s.one(c,'SELECT * FROM issuer_rebrand_history')['previous_issuer'],'internforu')
    email=s.one(c,'SELECT * FROM email_outbox');self.assertEqual(email['subject'],'Approved | InternNavo');self.assertIn('Sign in to InternNavo',email['body']);self.assertTrue(email['body'].endswith('InternNavo'))
