import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import closing
from fastapi.testclient import TestClient
import server as s
from app import app
from cloud_db import translate,Row

class CloudTests(unittest.TestCase):
 def test_sql_translation(self):
  self.assertEqual(translate('INSERT OR IGNORE INTO progress VALUES(?,?)'),'INSERT INTO progress VALUES(%s,%s) ON CONFLICT DO NOTHING')
  self.assertTrue(translate('INSERT OR REPLACE INTO settings VALUES(?,?)').endswith('ON CONFLICT (key) DO UPDATE SET value=excluded.value'))
  self.assertTrue(translate('INSERT INTO users(name,email,password) VALUES(?,?,?)').endswith('RETURNING id'))
  self.assertEqual(translate('BEGIN IMMEDIATE'),'SELECT pg_advisory_xact_lock(48075801)')
  row=Row(id=1,role='admin');self.assertEqual(row[0],1);self.assertEqual(dict(row),{'id':1,'role':'admin'})
 def test_serverless_routes_and_manual_payment(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(s,'DB',Path(tmp)/'test.sqlite'),patch.object(s,'URL','https://internnova-three.vercel.app'),patch.object(s,'FEE',100),patch.dict(os.environ,{'AUTH_PROVIDER':'local','VERCEL':'0','DATABASE_URL':'','ADMIN_EMAIL':'admin@example.test','ADMIN_PASSWORD':'test-admin-password-long','AUTO_APPROVE_APPLICATIONS':'true','AUTO_APPROVE_TASKS':'true','CRON_SECRET':'a'*40}),patch.object(s.notifications,'enabled',return_value=True),patch.object(s.notifications,'send',return_value='test-brevo-message') as send:
   s.init()
   student=TestClient(app,base_url=s.URL); admin=TestClient(app,base_url=s.URL)
   self.assertEqual(student.get('/').status_code,200);self.assertIn('080-navo',student.get('/').text)
   self.assertEqual(student.get('/api/health').json()['backend'],'fastapi')
   self.assertEqual(student.get('/api/ready').json()['database'],'sqlite')
   self.assertEqual(student.get('/api/config').json()['paymentFormUrl'],s.PAYMENT_FORM_URL)
   self.assertEqual(student.get('/api/not-found').status_code,401)
   self.assertEqual(student.get('/.env').status_code,404)
   self.assertEqual(student.get('/signature.png').status_code,404)
   self.assertEqual(student.get('/api/cron/maintenance').status_code,401)
   self.assertEqual(student.post('/api/register',json={'name':'Test','email':'test@example.test','password':'test-password-long'},headers={'Origin':'https://bad.example'}).status_code,403)
   self.assertEqual(student.post('/api/register',json={'name':'Test','email':'test@example.test','password':'test-password-long'}).status_code,201)
   self.assertEqual(admin.post('/api/login',json={'email':'admin@example.test','password':'test-admin-password-long'}).status_code,200)
   e=student.post('/api/apply',json={'program':'web'}).json()['enrollment']; self.assertEqual(send.call_count,1)
   self.assertTrue(student.get('/api/offer/'+str(e)).content.startswith(b'%PDF'))
   for i in range(3):self.assertEqual(student.post('/api/submit',json={'enrollment':e,'task':i,'repo':f'https://github.com/test/repo{i}','description':'This is a sample project description'}).status_code,200)
   for sub in admin.get('/api/admin').json()['submissions']:self.assertEqual(admin.post('/api/admin/review',json={'id':sub['id'],'score':80,'status':'accepted','feedback':'OK'}).status_code,200)
   self.assertEqual(student.post('/api/certificate',json={'enrollment':e}).status_code,403)
   payload={'enrollment':e,'utr':'123456789012','note':'Bank credit checked','confirmed':True}
   self.assertEqual(student.post('/api/admin/mark-paid',json=payload).status_code,403)
   self.assertEqual(admin.post('/api/admin/mark-paid',json=payload).status_code,200);self.assertEqual(send.call_count,2)
   cert=student.post('/api/certificate',json={'enrollment':e}).json()['id']
   self.assertTrue(student.get('/api/verify/'+cert+'/download').content.startswith(b'%PDF'))
   self.assertEqual(student.post('/api/payment',json={}).status_code,410)
   self.assertEqual(student.post('/api/youpi-webhook',json={}).status_code,410)
   self.assertEqual(admin.get('/api/cron/maintenance',headers={'Authorization':'Bearer '+'a'*40}).status_code,200)
   self.assertEqual(send.call_count,2)
   with patch.dict(os.environ,{'VERCEL':'1'}):
    self.assertEqual(student.get('/api/config').status_code,503)
    self.assertEqual(student.get('/api/health').status_code,200)
