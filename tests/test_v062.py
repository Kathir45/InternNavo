import io,json,os,sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server as s, learning_resources as lr, email_templates as et, notifications as n
class V062(unittest.TestCase):
 def test_html_email_and_safe_links(self):
  msg={'kind':'application_approved','subject':'Approved','recipient':'student@example.test','body':'Hello <Student>,\n\nWelcome!\n\nInternNavo'}
  with patch.dict(os.environ,{'EMAIL_PUBLIC_BASE_URL':'https://internforu.example.com','EMAIL_LOGO_URL':'','BREVO_API_KEY':'mock','BREVO_SENDER_EMAIL':'sender@example.test'}):
   html=et.render(msg);self.assertIn('https://internforu.example.com/logo.png',html);self.assertIn('https://internforu.example.com/dashboard?tab=internships',html);self.assertIn('&lt;Student&gt;',html);self.assertNotIn('Hello <Student>',html)
   with patch.object(n.urllib.request,'urlopen',return_value=io.BytesIO(b'{"messageId":"test-id"}')) as mock:
    self.assertEqual(n.send(msg,'InternNavo'),'test-id');payload=json.loads(mock.call_args.args[0].data);self.assertIn('htmlContent',payload);self.assertIn('textContent',payload)
   self.assertIn('Claim my certificate',et.render({**msg,'kind':'certificate_unlocked'}))
  with patch.dict(os.environ,{'EMAIL_PUBLIC_BASE_URL':'http://localhost:8765','EMAIL_LOGO_URL':''}):self.assertNotIn('href="http://localhost',et.render(msg))
 def test_public_catalogue(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(s,'DB',Path(tmp)/'db.sqlite'),patch.dict(os.environ,{'EMBED_DOCUMENT_HOSTS':'developer.mozilla.org attacker.test'}):
   s.init();c=s.db()
   try:
    h=object.__new__(s.Handler);h.user=lambda c:None
    sample={'id':{'videoId':'abcdefghijk'},'snippet':{'title':'Example video'}}
    lr.store(c,'HTML',sample);self.assertFalse(any(r['type']=='YouTube' for r in lr.catalog(c)['HTML']))
    lr.store(c,'HTML',sample,True);lr.store(c,'CSS',sample,True)
    d=h.route(c,'GET','/api/learning',b'')['resources'];self.assertEqual(set(d),set(s.RESOURCES));self.assertIn('https://www.youtube-nocookie.com/embed/abcdefghijk',[r['embed'] for r in d['CSS']]);self.assertIn('developer.mozilla.org',lr.doc_hosts());self.assertNotIn('attacker.test',lr.doc_hosts());self.assertFalse(lr.store(c,'HTML',{'id':{'videoId':'<script>'}},True))
    c.execute('UPDATE discovered SET fetched_at=0');self.assertFalse(any(r['type']=='YouTube' for r in lr.catalog(c)['HTML']))
   finally:c.close()
