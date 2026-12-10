import unittest
from unittest.mock import Mock
import server as s

class DisconnectTests(unittest.TestCase):
 def test_closed_browser_does_not_send_second_response(self):
  for phase in ('end_headers','write'):
   with self.subTest(phase=phase):
    h=object.__new__(s.Handler)
    h.send_response=Mock();h.send_header=Mock();h.end_headers=Mock();h.wfile=Mock();h.close_connection=False
    target=h.end_headers if phase=='end_headers' else h.wfile.write
    target.side_effect=ConnectionAbortedError(10053,'Client disconnected')
    h.send_data(200,{'ok':True})
    self.assertTrue(h.close_connection)
    h.send_response.assert_called_once_with(200)
