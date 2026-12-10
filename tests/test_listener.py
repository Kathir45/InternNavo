import os, sys, tempfile, threading, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server as s

class ListenerTests(unittest.TestCase):
 def test_exclusive_listener_and_proxy_independence(self):
  with tempfile.TemporaryDirectory() as temp, patch.object(s,'DB',Path(temp)/'test.sqlite'), patch.dict(os.environ,{'ADMIN_EMAIL':'admin@example.test','ADMIN_PASSWORD':'test-password-not-real','AUTH_PROVIDER':'local','HTTP_PROXY':'http://127.0.0.1:1','http_proxy':'http://127.0.0.1:1','NO_PROXY':'','no_proxy':''}):
   s.init()
   with s.ExclusiveHTTPServer(('127.0.0.1',0),s.Handler) as http:
    with self.assertRaises(OSError):
     s.ExclusiveHTTPServer(http.server_address,s.Handler)
    worker=threading.Thread(target=http.serve_forever,daemon=True);worker.start()
    try: self.assertIn('authenticated settings and emails',s.startup_route_check(http))
    finally: http.shutdown();worker.join()
