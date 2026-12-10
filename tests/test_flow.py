import os,sys,tempfile,unittest,threading,urllib.request,urllib.error,json,hashlib,hmac
from http.cookiejar import CookieJar
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server as s
class Flow(unittest.TestCase):
 def test_student_admin_and_payment(self):
  with tempfile.TemporaryDirectory() as tmp:
   s.DB=Path(tmp)/'test.sqlite'; s.FEE=9900
   os.environ.update(AUTO_APPROVE_APPLICATIONS='false',AUTO_APPROVE_TASKS='false',AUTH_PROVIDER='local',ADMIN_EMAIL='admin@test.local',ADMIN_PASSWORD='admin-test-password',YOUPI_WEBHOOK_SECRET='test-secret',YOUPI_MERCHANT_ID='test-merchant',YOUPI_MERCHANT_API_KEY='test-api-key')
   s.init(); http=s.ThreadingHTTPServer(('127.0.0.1',0),s.Handler); base='http://127.0.0.1:'+str(http.server_port);s.URL=base
   thread=threading.Thread(target=http.serve_forever,daemon=True);thread.start()
   student=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
   admin=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
   def request(client,path,body=None,expected=200,headers=None,binary=False):
    req=urllib.request.Request(base+path,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json',**(headers or {})})
    try: r=client.open(req)
    except urllib.error.HTTPError as e: r=e
    self.assertEqual(r.code,expected,r.read().decode(errors='replace') if r.code!=expected else '')
    data=r.read(); return data if binary else json.loads(data)
   try:
    self.assertIn(b'InternNavo',request(student,'/',binary=True)); request(student,'/api/register',{'name':'Test Student','email':'student@test.local','password':'test-password-123'},201)
    request(student,'/api/admin',expected=403); request(admin,'/api/login',{'email':'admin@test.local','password':'admin-test-password'})
    admin_data=request(admin,'/api/admin'); self.assertEqual(admin_data['automation'],{'AUTO_APPROVE_APPLICATIONS':False,'AUTO_APPROVE_TASKS':False}); self.assertEqual(admin_data['emails'],[]); self.assertIsInstance(admin_data['mailEnabled'],bool)
    self.assertEqual(request(student,'/api/health')['version'],s.VERSION)
    request(student,'/api/admin/settings',expected=403); request(student,'/api/admin/emails',expected=403)
    self.assertEqual(request(admin,'/api/admin/settings')['automation'],admin_data['automation']);self.assertEqual(request(admin,'/api/admin/emails')['emails'],[])
    request(admin,'/api/admin/settings',{'AUTO_APPROVE_APPLICATIONS':True,'AUTO_APPROVE_TASKS':True});self.assertTrue(request(admin,'/api/admin/settings')['automation']['AUTO_APPROVE_APPLICATIONS'])
    request(admin,'/api/admin/settings',{'AUTO_APPROVE_APPLICATIONS':False,'AUTO_APPROVE_TASKS':False}); self.assertTrue(request(student,'/api/task-guide/web',binary=True).startswith(b'%PDF')); self.assertTrue(request(urllib.request.build_opener(),'/api/task-guide/web',binary=True).startswith(b'%PDF')); request(student,'/api/task-guide/unknown',expected=404)
    request(student,'/api/apply',{'program':'web'}); e=request(student,'/api/dashboard')['enrollments'][0]['id']; request(student,'/api/certificate',{'enrollment':e},403)
    request(admin,'/api/admin/application',{'id':e,'status':'approved'}); self.assertTrue(request(student,f'/api/offer/{e}',binary=True).startswith(b'%PDF'))
    request(student,'/api/profile',{'goal':'Web Development','skills':['HTML'],'language':'English'}); self.assertNotIn('HTML',[x['skill'] for x in request(student,'/api/roadmap')['modules']]);request(student,'/api/progress',{'skill':'CSS','done':True})
    for i in range(3): request(student,'/api/submit',{'enrollment':e,'task':i,'repo':f'https://github.com/test/repo{i}','description':'A project explanation.'})
    for sub in request(admin,'/api/admin')['submissions']:request(admin,'/api/admin/review',{'id':sub['id'],'status':'accepted','score':80,'feedback':'Well done'})
    request(student,'/api/certificate',{'enrollment':e},403)
    os.environ.pop('YOUPI_MERCHANT_API_KEY')
    cfg=request(student,'/api/config'); self.assertEqual(cfg['paymentFormUrl'],'https://forms.gle/K12Wf3hYTzntfNvYA'); self.assertNotIn('fee',cfg); self.assertNotIn('fee',request(student,'/api/dashboard')['enrollments'][0])
    request(student,'/api/payment',{'enrollment':e},410)
    request(student,'/api/youpi-webhook',{'event':'RECONCILED'},410)
    self.assertEqual(request(admin,'/api/admin')['payments'],[])
    request(student,'/api/certificate',{'enrollment':e},403)
    request(admin,'/api/admin/mark-paid',{'enrollment':e,'utr':'123456789012','confirmed':True,'note':'Bank credit verified'})
    cert=request(student,'/api/certificate',{'enrollment':e})['id']; self.assertEqual(request(student,'/api/certificate',{'enrollment':e})['id'],cert)
    self.assertEqual(request(urllib.request.build_opener(),'/api/verify/'+cert)['status'],'valid'); self.assertTrue(request(student,'/api/certificate/'+cert,binary=True).startswith(b'%PDF')); self.assertTrue(request(urllib.request.build_opener(),'/api/verify/'+cert+'/download',binary=True).startswith(b'%PDF')); request(urllib.request.build_opener(),'/api/verify/invalid/download',expected=404); request(admin,'/api/admin/revoke',{'id':cert}); self.assertEqual(request(student,'/api/verify/'+cert)['status'],'revoked'); request(student,'/api/certificate/'+cert,expected=404); request(urllib.request.build_opener(),'/api/verify/'+cert+'/download',expected=404)
   finally: http.shutdown();http.server_close();thread.join()
if __name__=='__main__': unittest.main()
