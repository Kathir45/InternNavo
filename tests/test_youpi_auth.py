"""Regression checks for the retired gateway. Kept at the old filename for in-place upgrades."""
import unittest, os, tempfile
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
import server as s

class RetiredGateway(unittest.TestCase):
 def test_old_routes_disabled_even_with_old_environment(self):
  with tempfile.TemporaryDirectory() as td, patch.object(s,'DB',Path(td)/'test.sqlite'), patch.dict(os.environ,{'YOUPI_TEST_ENABLED':'true','YOUPI_MERCHANT_API_KEY':'old-test-key','YOUPI_WEBHOOK_SECRET':'old-test-secret'}):
   s.init()
   with closing(s.db()) as c:
    for path in ('/api/payment','/api/youpi-webhook','/api/payment-issue','/api/admin/reconcile'):
     for method in ('GET','POST'):
      with self.assertRaises(s.APIError) as ex: s.Handler.core_route(None,c,method,path,b'{}')
      self.assertEqual(ex.exception.status,410)
    self.assertEqual(c.execute('SELECT count(*) FROM payments').fetchone()[0],0)
