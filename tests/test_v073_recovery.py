import io, os, tempfile, time, unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
from PIL import Image, ImageDraw
import server as s
from config_loader import load_env
import install_signature

class RecoveryTests(unittest.TestCase):
 def test_env_formats_and_empty_inherited_values(self):
  with tempfile.TemporaryDirectory() as td:
   path=Path(td)/'.env'; value='YOUPI_MERCHANT_ID="test-merchant"\nYOUPI_MERCHANT_API_KEY=\'test-key\'\nBREVO_API_KEY=local-mail-key\n'
   for encoding in ('utf-8-sig','utf-16'):
    path.write_bytes(value.encode(encoding)); env={'YOUPI_MERCHANT_ID':'','BREVO_API_KEY':'explicit-env'}
    self.assertTrue(load_env(path,env));self.assertEqual(env['YOUPI_MERCHANT_ID'],'test-merchant');self.assertEqual(env['YOUPI_MERCHANT_API_KEY'],'test-key');self.assertEqual(env['BREVO_API_KEY'],'explicit-env')
 def test_recover_only_eligible_paid_and_no_duplicate_email(self):
  with tempfile.TemporaryDirectory() as td,patch.object(s,'DB',Path(td)/'test.sqlite'):
   s.init()
   with closing(s.db()) as c,c:
    uid=c.execute("INSERT INTO users(name,email,password) VALUES('Test','example@example.test','unused')").lastrowid
    def enrollment(program,paid,revoked=False):
     eid=c.execute("INSERT INTO enrollments(user_id,program,status,created,approved,fee) VALUES(?,?,'approved',?,?,100)",(uid,program,s.now(),s.now())).lastrowid
     for i in range(3):c.execute("INSERT INTO submissions(enrollment,task,repo,description,status,score) VALUES(?,?,?,?,'accepted',80)",(eid,i,'https://github.com/test/repo'+str(i),'Done'))
     if paid:c.execute("INSERT INTO payments(id,enrollment,amount,status,created) VALUES(?,?,100,'reconciled',?)",('PAY-'+str(eid),eid,s.now()))
     if revoked:c.execute("INSERT INTO certificates VALUES(?,?,?,?,?,?,?,'revoked')",('REVOKED-'+str(eid),eid,'Test',s.P[program]['title'],s.now(),s.now(),s.BRAND))
     return eid
    programs=list(s.P); missed=enrollment(programs[0],True); unpaid=enrollment(programs[1],False); revoked=enrollment(programs[2],True,True); sent=enrollment(programs[3],True); s.milestones(c,sent);c.execute("UPDATE email_outbox SET status='sent',provider_id='old-provider-id' WHERE enrollment=?",(sent,))
   s.init();s.init()
   with closing(s.db()) as c:
    self.assertEqual({r['enrollment'] for r in s.rows(c,'SELECT * FROM email_outbox')},{missed,sent});self.assertEqual(s.one(c,'SELECT status FROM email_outbox WHERE enrollment=?',(sent,))['status'],'sent')
   with patch.object(s.notifications,'enabled',return_value=True),patch.object(s.notifications,'send',return_value='test-provider-id') as send:
    stop=s.notifications.start(s.db,s.BRAND)
    try:
     deadline=time.time()+5
     while time.time()<deadline:
      with closing(s.db()) as c:
       if s.one(c,'SELECT status FROM email_outbox WHERE enrollment=?',(missed,))['status']=='sent':break
      time.sleep(.1)
     self.assertEqual(send.call_count,1);self.assertEqual(send.call_args.args[0]['kind'],'certificate_unlocked')
     with closing(s.db()) as c:self.assertEqual(s.one(c,'SELECT provider_id FROM email_outbox WHERE enrollment=?',(missed,))['provider_id'],'test-provider-id')
    finally:stop.set()
 def test_signature_install_and_pdf_embedding(self):
  # A labeled synthetic fixture, not the issuer's real signature.
  with tempfile.TemporaryDirectory() as td,patch.object(install_signature,'BASE',Path(td)):
   base=Path(td); original=base/'original.png'; image=Image.new('RGB',(320,120),'white');draw=ImageDraw.Draw(image);draw.rectangle((40,30,280,90),outline='black',width=3);draw.text((70,45),'TEST IMAGE - NOT SIGNATURE',fill='black');image.save(original)
   install_signature.install(original);sig=s.documents.signature_path(base_path=base);self.assertTrue(sig)
   cert={'id':'NAVO-TEST','student':'Sample Student','program':'Web Development','issued':'2026-12-06','started':'2026-12-06','issuer':'InternNavo'}
   def image_count(pdf):return pdf.count(b'/Subtype /Image')
   with patch.object(s.documents,'signature_path',return_value=''):
    unsigned=s.documents.certificate(cert,'http://localhost:8765',base_path=s.BASE)
   signed=s.documents.certificate(cert,'http://localhost:8765',signature_file=sig,base_path=s.BASE)
   self.assertGreater(image_count(signed),image_count(unsigned))
   e={'approved':'2026-12-06','created':'2026-12-06','fee':100,'id':1}
   offer=s.documents.offer(s.BRAND,'Sample Student','test@example.test',e,s.P['web'],'http://localhost:8765',True,sig)
   with patch.object(s.documents,'signature_path',return_value=''):
    unsigned_offer=s.documents.offer(s.BRAND,'Sample Student','test@example.test',e,s.P['web'],'http://localhost:8765',True)
   self.assertGreater(image_count(offer),image_count(unsigned_offer))
   (base/'signature.png').write_bytes(b'invalid');self.assertEqual(s.documents.signature_path(base_path=base),'')
