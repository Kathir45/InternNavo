import json,os,sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server as s,email_templates as et
class V063(unittest.TestCase):
 def test_review_window_manual_decisions_and_worker(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(s,'DB',Path(tmp)/'db.sqlite'),patch.object(s,'FEE',0),patch.dict(os.environ,{'AUTO_APPROVE_APPLICATIONS':'true','AUTO_APPROVE_TASKS':'true'}):
   s.init(); c=s.db(); self.addCleanup(c.close)
   uid=c.execute("INSERT INTO users(name,email,password) VALUES('Learner','learner@example.test','unused')").lastrowid
   h=object.__new__(s.Handler);h.user=lambda c:{'id':uid,'role':'student'}
   def call(path,data):return h.route(c,'POST','/api/'+path,json.dumps(data).encode())
   eid=call('apply',{'program':'web'})['enrollment']
   def submit(i):return call('submit',{'enrollment':eid,'task':i,'repo':f'https://github.com/student/project{i}','description':'My completed project.'})
   with patch.object(s,'repo_check',return_value=(True,'public')) as check:
    for i in range(5):self.assertEqual(submit(i)['status'],'pending')
    c.commit(); subs=s.rows(c,'SELECT * FROM submissions ORDER BY task'); stamp=max(x['submitted_at'] for x in subs)
    self.assertEqual(call('recheck-submission',{'id':subs[0]['id']})['status'],'pending'); check.assert_not_called()
    s.process_due_reviews(min(x['submitted_at'] for x in subs)+s.REVIEW_SECONDS-1);check.assert_not_called()
    h.user=lambda c:{'id':uid,'role':'admin'}
    call('admin/review',{'id':subs[0]['id'],'status':'accepted','score':90,'feedback':'Manual approval'})
    call('admin/review',{'id':subs[1]['id'],'status':'changes','score':20,'feedback':'Manual changes'})
    c.commit()
    with patch.object(s,'repo_check',side_effect=lambda repo:(False,'private') if repo.endswith('4') else (True,'public')):
     s.process_due_reviews(stamp+s.REVIEW_SECONDS)
    self.assertEqual([x['status'] for x in s.rows(c,'SELECT * FROM submissions ORDER BY task')],['accepted','changes','accepted','accepted','pending'])
    self.assertEqual(s.one(c,'SELECT feedback FROM submissions WHERE task=0')['feedback'],'Manual approval')
    self.assertEqual({r['kind'] for r in s.rows(c,'SELECT * FROM email_outbox')},{'application_approved','certificate_unlocked'})
    s.process_due_reviews(stamp+s.REVIEW_SECONDS);self.assertEqual(len(s.rows(c,'SELECT * FROM email_outbox')),2)
    # A stale snapshot must not overwrite a manual decision, even when the repo passes.
    self.assertEqual(s.evaluate_due(c,subs[1],stamp+s.REVIEW_SECONDS)['status'],'changes')
    c.commit()
    h.user=lambda c:{'id':uid,'role':'student'}
    self.assertEqual(submit(1)['status'],'pending');c.commit()
    self.assertNotEqual(s.one(c,'SELECT revision FROM submissions WHERE task=1')['revision'],subs[1]['revision'])
    self.assertEqual(s.evaluate_due(c,subs[1],stamp+s.REVIEW_SECONDS)['status'],'pending');c.commit()
    c.execute("INSERT OR REPLACE INTO settings VALUES('AUTO_APPROVE_TASKS','false')");c.commit()
    s.process_due_reviews(stamp+s.REVIEW_SECONDS+7200);self.assertEqual(s.one(c,'SELECT status FROM submissions WHERE task=4')['status'],'pending')
   s.init();self.assertEqual(s.one(c,'SELECT submitted_at FROM submissions WHERE task=0')['submitted_at'],subs[0]['submitted_at'])
 def test_email_specific_links(self):
  with patch.dict(os.environ,{'EMAIL_PUBLIC_BASE_URL':'https://example.com','EMAIL_LOGO_URL':''}):
   for kind,tab in [('application_approved','internships'),('certificate_unlocked','certificates')]:
    msg={'kind':kind,'enrollment':42,'body':'Hello Student','subject':'Test'}
    url=f'https://example.com/dashboard?tab={tab}&enrollment=42'
    self.assertIn(url,et.plain(msg));self.assertIn(url.replace('&','&amp;'),et.render(msg))
 def test_legacy_pending_migration(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(s,'DB',Path(tmp)/'db.sqlite'):
   s.init()
   with s.db() as c:
    u=c.execute("INSERT INTO users(name,email,password) VALUES('Legacy','legacy@example.test','unused')").lastrowid
    eid=c.execute("INSERT INTO enrollments(user_id,program,status,created,fee) VALUES(?,'web','approved','2025-01-01',0)",(u,)).lastrowid
    c.execute("INSERT INTO submissions(enrollment,task,repo,description) VALUES(?,0,'https://github.com/test/project','Old submission')",(eid,))
   s.init()
   with s.db() as c:
    sub=s.one(c,'SELECT * FROM submissions');self.assertEqual(sub['next_check']-sub['submitted_at'],s.REVIEW_SECONDS);self.assertTrue(sub['revision']);self.assertEqual(sub['status'],'pending')
