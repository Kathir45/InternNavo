import os,sys,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
from contextlib import closing
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server as s

class Providers(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.old_db=s.DB;s.DB=Path(self.tmp.name)/'test.sqlite';s.init()
  self.c=s.db(); self.addCleanup(self.tmp.cleanup);self.addCleanup(setattr,s,'DB',self.old_db);self.addCleanup(self.c.close)
  self.handler=object.__new__(s.Handler)
  self.handler.user=lambda c:None
 def test_cloud_auth(self):
  remote={'id':'12345678-1234-1234-1234-123456789abc','email':'cloud@test.local','email_confirmed_at':'2026-12-05','user_metadata':{'full_name':'Cloud Student','role':'admin'}}
  def fake(endpoint,body=None,token=None):
   if endpoint=='signup': return {'user':remote}
   if endpoint.startswith('token?'): return {'access_token':'fake-user-token','expires_in':3600}
   self.assertEqual(token,'fake-user-token');return remote
  with patch.dict(os.environ,{'AUTH_PROVIDER':'supabase'}),patch.object(s,'supabase_auth',side_effect=fake):
   status,body,*_=self.handler.route(self.c,'POST','/api/register',json.dumps({'name':'Cloud Student','email':'cloud@test.local','password':'test-password-123'}).encode());self.assertEqual(status,201);self.assertTrue(body['confirmationRequired']);self.assertIsNone(s.one(self.c,'SELECT * FROM users WHERE email=?',('cloud@test.local',)))
   for i in range(2):
    result=self.handler.route(self.c,'POST','/api/login',json.dumps({'email':'cloud@test.local','password':'test-password-123'}).encode());self.assertIn('Max-Age=3600',result[3]['Set-Cookie'])
   row=s.one(self.c,'SELECT * FROM users WHERE supabase_uid=?',(remote['id'],));self.assertEqual(row['role'],'student');self.assertNotEqual(row['password'],s.pw('test-password-123',row['password'].split(':')[0]));self.assertEqual(self.c.execute('SELECT count(*) FROM users WHERE supabase_uid=?',(remote['id'],)).fetchone()[0],1)
   remote['email_confirmed_at']=None
   with self.assertRaises(s.APIError):self.handler.route(self.c,'POST','/api/login',json.dumps({'email':'cloud@test.local','password':'test-password-123'}).encode())
 def test_gemini_roadmap_and_youtube_discovery(self):
  uid=self.c.execute('INSERT INTO users(name,email,password) VALUES(?,?,?)',('Test','user@test.local',s.pw('password-12345'))).lastrowid
  self.handler.user=lambda c:{'id':uid,'role':'student','skills':'[]','goal':'Web Development','language':'English'}
  skills=s.P['web']['skills']
  def gemini(url,body,headers):
   self.assertIn('generateContent',url);self.assertEqual(headers['x-goog-api-key'],'test-key');self.assertNotIn('user@test.local',str(body));return {'candidates':[{'content':{'parts':[{'text':json.dumps({'skills':skills,'reasons':{skill:'Practice' for skill in skills}})}]}}]}
  with patch.dict(os.environ,{'GEMINI_API_KEY':'test-key','GEMINI_MODEL':'test-model'}),patch.object(s,'http_json',side_effect=gemini) as mock:
   for i in range(2):self.assertEqual(self.handler.route(self.c,'GET','/api/roadmap',b'')['mode'],'Gemini-assisted')
   self.assertEqual(mock.call_count,1)
  self.handler.user=lambda c:{'id':uid,'role':'admin'}
  def youtube(url,body=None,headers=None):
   self.assertNotIn('test-key',url);self.assertEqual(headers['x-goog-api-key'],'test-key');return {'items':[{'id':{'videoId':'abcdefghijk'},'snippet':{'title':'Sample lesson'}}]}
  with patch.dict(os.environ,{'YOUTUBE_API_KEY':'test-key'}),patch.object(s,'http_json',side_effect=youtube):
   self.handler.route(self.c,'POST','/api/admin/discover',b'{"skill":"HTML"}')
   resource=s.one(self.c,'SELECT * FROM discovered WHERE id=?',('abcdefghijk',));self.assertEqual(resource['status'],'pending')
   self.handler.route(self.c,'POST','/api/admin/resource',b'{"id":"abcdefghijk","status":"approved"}')
   self.assertEqual(s.one(self.c,'SELECT * FROM discovered WHERE id=?',('abcdefghijk',))['status'],'approved')

if __name__=='__main__':unittest.main()
