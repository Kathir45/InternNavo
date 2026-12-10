import os, sys, tempfile, threading, unittest, urllib.request, urllib.error, json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server as s

class Routes(unittest.TestCase):
 def test_real_listener_and_routes(self):
  with tempfile.TemporaryDirectory() as temp, patch.object(s,'DB',Path(temp)/'routes.sqlite'), patch.dict(os.environ,{'ADMIN_EMAIL':'route-admin@example.test','ADMIN_PASSWORD':'test-password-not-real','AUTH_PROVIDER':'local'}):
   s.init()
   http=s.ExclusiveHTTPServer(('127.0.0.1',0),s.Handler)
   worker=threading.Thread(target=http.serve_forever,daemon=True);worker.start()
   try:
    self.assertIn('authenticated settings and emails',s.startup_route_check(http))
    base='http://127.0.0.1:'+str(http.server_port)
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for program in s.PROGRAMS:
     for path in ('/api/task-guide/'+program['id'],'/downloads/task-guide/'+program['id']+'.pdf'):
      with opener.open(base+path+'?test=1') as response:
       self.assertEqual(response.headers['X-Internforu-Route'],'public-task-guide')
       self.assertEqual(response.headers['X-Internforu-Instance'],s.INSTANCE)
       self.assertTrue(response.read().startswith(b'%PDF'))
    with opener.open(base+'/skills') as response:
     self.assertIn('frame-src https://www.youtube-nocookie.com',response.headers['Content-Security-Policy']);self.assertIn(b'v=081',response.read())
    with opener.open(base+'/api/learning') as response: self.assertEqual(set(json.load(response)['resources']),set(s.RESOURCES))
    with opener.open(base+'/logo.png') as response: self.assertTrue(response.read().startswith(b'\x89PNG'))
    with opener.open(base+'/brand-logo.png') as response: self.assertEqual(response.headers['Content-Type'],'image/png');self.assertTrue(response.read().startswith(b'\x89PNG'))
    for tab in ('emails','settings'):
     with opener.open(base+'/admin?tab='+tab) as response: self.assertIn(b'v=081',response.read())
    for path in ('/api/admin/settings','/api/admin/emails'):
     with self.assertRaises(urllib.error.HTTPError) as e: opener.open(base+path+'?test=1')
     self.assertEqual(e.exception.code,401);e.exception.close()
    with s.db() as c: self.assertEqual(c.execute('SELECT count(*) FROM sessions').fetchone()[0],0)
   finally: http.shutdown();http.server_close();worker.join()
