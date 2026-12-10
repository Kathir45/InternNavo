import base64, io, json, os, tempfile, threading, unittest, urllib.request, urllib.error, hmac, hashlib
from pathlib import Path
from http.cookiejar import CookieJar
from contextlib import closing
from unittest.mock import patch
from PIL import Image
import server as s

class PaymentSupport(unittest.TestCase):
 def test_support_and_manual_payment(self):
  with tempfile.TemporaryDirectory() as td, patch.object(s,'DB',Path(td)/'db.sqlite'), patch.object(s,'FEE',100), patch.dict(os.environ,{'ADMIN_EMAIL':'admin@support.test','ADMIN_PASSWORD':'test-admin-password','AUTH_PROVIDER':'local','AUTO_APPROVE_APPLICATIONS':'true','AUTO_APPROVE_TASKS':'false','YOUPI_WEBHOOK_SECRET':'test-secret'}):
   s.init(); http=s.ThreadingHTTPServer(('127.0.0.1',0),s.Handler); base='http://127.0.0.1:'+str(http.server_port)
   t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
   def client():return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
   stu,admin,other,anon=client(),client(),client(),client()
   def req(cl,path,data=None,status=200,binary=False,headers=None):
    r=urllib.request.Request(base+'/api/'+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json',**(headers or {})})
    try: response=cl.open(r)
    except urllib.error.HTTPError as err: response=err
    with response:
     b=response.read();self.assertEqual(response.code,status,b[:400]);return b if binary else json.loads(b)
   try:
    for cl,name,email in [(stu,'Test Student','one@support.test'),(other,'Other Student','two@support.test')]:
     req(cl,'register',{'name':name,'email':email,'password':'test-password-123'},201)
     req(cl,'apply',{'program':'web'})
    req(admin,'login',{'email':'admin@support.test','password':'test-admin-password'})
    e=req(stu,'dashboard')['enrollments'][0]['id']; e2=req(other,'dashboard')['enrollments'][0]['id']
    buf=io.BytesIO();Image.new('RGB',(100,100),'white').save(buf,'PNG'); screenshot='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()
    data={'enrollment':e,'name':'Test Student','email':'one@support.test','comments':'Payment not reflected','screenshot':screenshot}
    confirm={'enrollment':e,'utr':'123456789012','note':'Independently checked bank statement','confirmed':True}
    req(stu,'payment-issue',data,410);req(admin,'admin/mark-paid',confirm,409)
    # Complete required tasks for two different enrollments.
    with closing(s.db()) as c,c:
     for eid in (e,e2):
      for i in range(3): c.execute("INSERT INTO submissions(enrollment,task,repo,description,status,score) VALUES(?,?,?,?,'accepted',80)",(eid,i,f'https://github.com/test/repo{i}','Completed'))
    req(other,'payment-issue',data,410);req(stu,'payment-issue',data,410)
    # Seed a historical issue (new evidence belongs in the Google Form).
    buf=io.BytesIO();Image.new('RGB',(100,100),'white').save(buf,'JPEG')
    with closing(s.db()) as c,c:
     issue=c.execute("INSERT INTO payment_issues(enrollment,name,email,comments,screenshot,created) VALUES(?,?,?,?,?,?)",(e,'Test Student','one@support.test','Historical payment evidence',buf.getvalue(),s.now())).lastrowid
    req(stu,f'admin/payment-issue/{issue}/screenshot',status=403);req(anon,f'admin/payment-issue/{issue}/screenshot',status=401)
    self.assertTrue(req(admin,f'admin/payment-issue/{issue}/screenshot',binary=True).startswith(b'\xff\xd8'))
    self.assertNotIn('screenshot',req(admin,'admin')['paymentIssues'][0]);self.assertFalse(req(stu,'dashboard')['enrollments'][0]['paid'])
    req(stu,'certificate',{'enrollment':e},403);req(stu,'admin/mark-paid',confirm,403);req(admin,'admin/mark-paid',{**confirm,'confirmed':False},400)
    req(admin,'admin/payment-issue-reject',{'id':issue});self.assertEqual(req(stu,'dashboard')['enrollments'][0]['paymentIssues'][0]['status'],'rejected')
    with closing(s.db()) as c,c: c.execute("UPDATE payment_issues SET status='pending' WHERE id=?",(issue,))
    req(admin,'admin/mark-paid',confirm);req(admin,'admin/mark-paid',confirm,409);req(admin,'admin/mark-paid',{**confirm,'enrollment':e2},409)
    dashboard=req(stu,'dashboard')['enrollments'][0];self.assertTrue(dashboard['paid']);self.assertEqual(dashboard['paymentIssues'][0]['status'],'resolved');self.assertIn('id',req(stu,'certificate',{'enrollment':e}));req(other,'certificate',{'enrollment':e2},403)
    audit=req(admin,'admin')['manualPaymentAudit'];self.assertEqual(len(audit),1);self.assertEqual(audit[0]['utr'],confirm['utr'])
    with closing(s.db()) as c,c:
     self.assertEqual(c.execute("SELECT COUNT(*) FROM email_outbox WHERE enrollment=? AND kind='certificate_unlocked'",(e,)).fetchone()[0],1)
     c.execute("INSERT INTO payments(id,enrollment,amount,gateway_id,status,created) VALUES('late',?,100,'gateway-late','created',?)",(e,s.now()))
    event={'orderId':'late','paymentId':'gateway-late','currency':'INR','amountPaise':100,'event':'SUCCESS','method':'UPI','utr':confirm['utr']};sig='sha256='+hmac.new(b'test-secret',json.dumps(event).encode(),hashlib.sha256).hexdigest()
    req(anon,'youpi-webhook',event,410,headers={'X-Gateway-Signature':sig,'X-Gateway-Delivery-Id':'late-delivery'})
    with closing(s.db()) as c: self.assertEqual(s.one(c,"SELECT status FROM payments WHERE id='late'")['status'],'created')
   finally:http.shutdown();http.server_close();t.join()
