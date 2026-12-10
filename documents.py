import io
from pathlib import Path
from reportlab.lib.utils import ImageReader
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether, Image
from task_details import DETAILS
from catalog import RESOURCES
INK=colors.HexColor('#17213b'); BLUE=colors.HexColor('#5146c9'); MUTED=colors.HexColor('#52617a')
LOGO=Path(__file__).resolve().parent/'public'/'brand-logo.png'
ICON=Path(__file__).resolve().parent/'public'/'logo.png'
def draw_brand(c,brand,x,y,w,h,center=False):
 if str(brand).lower()!='internnavo' or not LOGO.exists():return False
 img=ImageReader(str(LOGO));iw,ih=img.getSize();scale=min(w/iw,h/ih);dw,dh=iw*scale,ih*scale
 c.drawImage(img,x-dw/2 if center else x,y+(h-dh)/2,dw,dh,mask='auto');return True

def render(title,brand,story):
 out=io.BytesIO(); doc=SimpleDocTemplate(out,pagesize=A4,rightMargin=48,leftMargin=48,topMargin=86,bottomMargin=55,title=title,author=brand)
 def frame(c,d):
  w,h=A4;c.setFillColor(BLUE);c.rect(0,h-10,w,10,fill=1,stroke=0);c.setFillColor(INK);c.setFont('Helvetica-Bold',15);
  if not draw_brand(c,brand,48,h-51,160,34):c.drawString(48,h-43,brand[:65])
  c.setFont('Helvetica',9);c.setFillColor(MUTED);c.drawRightString(w-48,h-43,'INTERNSHIP PROGRAMME');c.setStrokeColor(colors.HexColor('#d9dfed'));c.line(48,h-57,w-48,h-57);c.line(48,42,w-48,42);c.setFont('Helvetica',8);c.drawString(48,28,'Virtual project-based learning | '+brand[:55]);c.drawRightString(w-48,28,f'Page {d.page}')
 doc.build(story,onFirstPage=frame,onLaterPages=frame);return out.getvalue()
styles=getSampleStyleSheet()
styles.add(ParagraphStyle(name='DocTitle',fontName='Helvetica-Bold',fontSize=24,leading=29,textColor=INK,spaceAfter=13))
styles.add(ParagraphStyle(name='DocBody',fontName='Helvetica',fontSize=10.5,leading=15,textColor=INK,spaceAfter=8))
styles.add(ParagraphStyle(name='DocHeading',fontName='Helvetica-Bold',fontSize=12,leading=16,textColor=BLUE,spaceBefore=9,spaceAfter=5))
def p(t,style='DocBody'):return Paragraph(escape(str(t)),styles[style])
def heading(t):return p(t,'DocHeading')
def signature_path(configured='',base_path=None):
 # Accept a real readable raster image, not a nonexistent or corrupt asset.
 base=Path(base_path or Path(__file__).resolve().parent)
 candidates=[base/'signature.png']
 if configured:
  custom=Path(configured); candidates.append(custom if custom.is_absolute() else base/custom)
 for path in candidates:
  try:
   from PIL import Image as PILImage
   with PILImage.open(path) as img:
    if img.format not in ('PNG','JPEG','WEBP') or img.width*img.height>16000000 or getattr(img,'is_animated',False):continue
    img.load()
   return str(path)
  except (OSError,ValueError):continue
 return ''
def offer(brand,name,email,e,program,url,auto,signature_file=''):
 # Compact letter-specific styles keep the signature and closing on the same page.
 offer_styles={
  'DocTitle':ParagraphStyle('OfferTitle',parent=styles['DocTitle'],fontSize=22,leading=25,spaceAfter=8),
  'DocBody':ParagraphStyle('OfferBody',parent=styles['DocBody'],fontSize=10,leading=13,spaceAfter=5),
  'DocHeading':ParagraphStyle('OfferHeading',parent=styles['DocHeading'],fontSize=11.5,leading=14,spaceBefore=6,spaceAfter=4)}
 def p(t,style='DocBody'):return Paragraph(escape(str(t)),offer_styles[style])
 def heading(t):return p(t,'DocHeading')
 items=[('Reference',f"INT-{e['id']:06d}"),('Internship domain',program['title']),('Mode / duration','Virtual, self-paced; nominal duration: 1 month'),('Start date',e['approved'][:10]),('Skills',', '.join(program['skills'])),('Completion requirement','At least 3 of 5 assigned projects approved')]
 table=Table([[p(a),p(b)] for a,b in items],colWidths=[128,370]);table.setStyle(TableStyle([('BACKGROUND',(0,0),(0,-1),colors.HexColor('#f0f2fa')),('VALIGN',(0,0),(-1,-1),'TOP'),('LINEBELOW',(0,0),(-1,-1),.35,colors.HexColor('#d9dfed')),('TOPPADDING',(0,0),(-1,-1),3),('BOTTOMPADDING',(0,0),(-1,-1),2)]))
 story=[p('Internship offer letter','DocTitle'),p('Date: '+e['approved'][:10]),p('To: '+name+' | '+email),heading('Subject: Offer of virtual internship in '+program['title']),p('Dear '+name+','),p('We are pleased to confirm your acceptance into the '+brand+' virtual project-based internship programme. This letter sets out the scope and terms of your participation.'),table,heading('Scope and expectations'),p(program['description']),p('Assigned projects: '+ '; '.join(program['tasks'])+'.'),p('Complete your own work, document the implementation, and submit a GitHub repository and explanation through your dashboard. Follow the task guide for detailed deliverables. '+('Automatic acceptance, if enabled, occurs only after a 72-hour administrator review window and verifies public repository availability, not technical proficiency. ' if auto else '')+'Manual reviews require a score of at least 60/100. A completion certificate is available after three accepted tasks and completion of the certificate verification process.'),heading('Terms of participation'),p('This is an educational, self-paced programme, not an employment offer or promise of stipend, placement or academic credit. Respect intellectual property and privacy; do not upload secrets. The organisation may investigate invalid or plagiarised submissions and revoke invalid credentials.'),p('Access your internship workspace at '+url+'/dashboard.'),]
 signature_file=signature_file or signature_path()
 signed=[p('Sincerely,')]
 if signature_file:
  try:
   image=ImageReader(signature_file); iw,ih=image.getSize(); scale=min(155/iw,40/ih); stamp=Image(signature_file,width=iw*scale,height=ih*scale); stamp.hAlign='LEFT'; signed.append(stamp)
  except (OSError,ValueError): pass
 signed.append(p(brand+' | Internship Administration')); story.append(KeepTogether(signed))
 return render('Internship offer letter',brand,story)
def guide(brand,program,url):
 story=[p(program['title'],'DocTitle'),p('Practical internship | Project brief and submission handbook'),p(program['description']),heading('Programme requirements'),p('Mode: virtual and self-paced. Skills: '+', '.join(program['skills'])+'. Complete at least three of the five tasks. Each submission must use your own work, a public GitHub repository and a project explanation (10–2000 characters). All submissions start pending. Automatic acceptance, when enabled, checks public repository availability after 72 hours; manual reviews require 60/100. Do not upload personal data or API keys.'),heading('Submission checklist'),p('Create a separate repository for each task. Include a clear README with setup instructions, approach, features, screenshots or sample outputs and test results. Cite external resources and datasets. Submit the repository URL and explanation through '+url+'/dashboard. If changes are requested, correct and resubmit.'),Spacer(1,10)]
 for i,(title,detail) in enumerate(zip(program['tasks'],DETAILS[program['id']])):
  if i in (1,3):story.append(PageBreak())
  objective,requirements,deliverables,checks=detail
  story.extend([KeepTogether([heading(f'Task {i+1:02d} | {title}'),p('Objective: '+objective),p('Requirements: '+requirements),p('Deliverables: '+deliverables),p('Acceptance checks: '+checks),p('Suggested evaluation: functionality / outcomes 40%, requirements 30%, documentation 20%, presentation 10%. These are guidance for human review, not automated scores.'),Spacer(1,10)])])
 story.extend([PageBreak(),p('Learning resources','DocTitle'),p('Free reference material and optional tutorial searches. External content may change; check the source and licensing before reuse.')])
 for skill in program['skills']:
  story.append(heading(skill))
  for title,link,kind in RESOURCES[skill]:
   story.append(Paragraph(f'<link href="{escape(link, {chr(34): chr(38)+"quot;"})}" color="#5146c9">{escape(title)}</link> ({escape(kind)})',styles['DocBody']))
 return render('Internship task guide - '+program['title'],brand,story)


def certificate(cert,base_url,signatory='',signatory_title='Internship Programme Administration',signature_file='',base_path=None):
 """Render the immutable registry record; an optional actual signature is supplied by the issuer."""
 from pathlib import Path
 from reportlab.pdfgen import canvas
 from reportlab.lib.pagesizes import landscape
 from reportlab.lib.utils import ImageReader
 from reportlab.pdfbase.pdfmetrics import stringWidth
 import qrcode
 w,h=landscape(A4); out=io.BytesIO(); c=canvas.Canvas(out,pagesize=(w,h));c.setTitle('Certificate of Internship Completion');c.setAuthor(cert['issuer'])
 navy=colors.HexColor('#172440'); gold=colors.HexColor('#b28b43'); darkgold=colors.HexColor('#86642c'); pale=colors.HexColor('#e9dcc0'); ivory=colors.HexColor('#fffdf7'); muted=colors.HexColor('#52617a')
 def fill(col):c.setFillColor(col)
 def rect(x,y,ww,hh,col):fill(col);c.rect(x,y,ww,hh,fill=1,stroke=0)
 def line(x1,y1,x2,y2,col=gold,width=.8):c.setStrokeColor(col);c.setLineWidth(width);c.line(x1,y1,x2,y2)
 def text(t,x,y,size,font='Helvetica',col=navy,align='center',limit=680):
  t=str(t).replace('\n',' ').replace('\r',' ');size=min(size,size*limit/max(1,stringWidth(t,font,size)));c.setFont(font,size);fill(col);getattr(c,{'center':'drawCentredString','left':'drawString','right':'drawRightString'}[align])(x,y,t)
 def poly(points,col):
  path=c.beginPath();path.moveTo(*points[0]);[path.lineTo(*pt) for pt in points[1:]];path.close();fill(col);c.drawPath(path,fill=1,stroke=0)
 rect(0,0,w,h,ivory);rect(0,0,w,14,navy);rect(0,h-14,w,14,navy)
 c.setStrokeColor(gold);c.setLineWidth(1.25);c.rect(27,27,w-54,h-54,fill=0,stroke=1);c.setStrokeColor(pale);c.setLineWidth(.65);c.rect(33,33,w-66,h-66,fill=0,stroke=1)
 for sx,sy in [(0,0),(w,0),(0,h),(w,h)]:
  dx=1 if sx==0 else -1;dy=1 if sy==0 else -1
  poly([(sx,sy),(sx+dx*156,sy),(sx,sy+dy*156)],navy)
  poly([(sx+dx*14,sy),(sx+dx*166,sy),(sx,sy+dy*166),(sx,sy+dy*152)],gold)
  poly([(sx,sy),(sx+dx*106,sy),(sx,sy+dy*106)],navy)
 # Brand monogram and typographic hierarchy
 cx=w/2;initials=''.join(part[0].upper() for part in str(cert['issuer']).split()[:2]) or 'I'
 if not draw_brand(c,cert['issuer'],cx,h-110,238,58,center=True):
  fill(navy);c.roundRect(cx-17,h-79,34,34,7,fill=1,stroke=0);text(initials,cx,h-68,15,'Helvetica-Bold',ivory,limit=29);text(cert['issuer'],cx,h-105,19,'Helvetica-Bold',limit=590)
 text('VIRTUAL  /  PROJECT-BASED LEARNING',cx,h-124,9,'Helvetica-Bold',darkgold)
 line(cx-83,h-139,cx+83,h-139)
 text('Certificate of Completion',cx,h-187,36,'Times-Bold',limit=670)
 text('This certificate is proudly presented to',cx,h-221,13,'Helvetica',muted)
 text(cert['student'],cx,h-270,39,'Times-BoldItalic',limit=666)
 line(cx-220,h-282,cx+220,h-282,pale,.9)
 text('in recognition of meeting the completion requirements for the virtual internship in',cx,h-310,12,'Helvetica',muted)
 text(cert['program'],cx,h-345,25,'Helvetica-Bold',limit=670)
 text('The recipient completed the required project submissions as part of a guided,',cx,h-374,11.3,'Helvetica',muted)
 text('self-paced programme focused on practical learning and independent project work.',cx,h-390,11.3,'Helvetica',muted)
 text('Internship period: 1 month',cx,h-414,11,'Helvetica-Bold')
 # Signature, credential details and real QR in a balanced footer.
 x=76;line(x,105,x+190,105,navy,.7)
 sig_loaded=False
 signature_file=signature_file or signature_path(base_path=base_path)
 if signature_file:
  try:
   signature=Path(signature_file);signature=signature if signature.is_absolute() else Path(base_path or '.')/signature
   img=ImageReader(str(signature));iw,ih=img.getSize();scale=min(165/iw,37/ih);c.drawImage(img,x+(190-iw*scale)/2,109,iw*scale,ih*scale,mask='auto');sig_loaded=True
  except (OSError,ValueError):pass
 if not sig_loaded:text(signatory or 'Issued electronically',x+95,119,17,'Times-Italic',navy,limit=190)
 text(signatory if sig_loaded and signatory else 'Authorized signatory' if not signatory else signatory_title,x+95,91,9,'Helvetica-Bold',limit=190)
 text(signatory_title if sig_loaded or not signatory else 'Authorized signatory',x+95,78,8.5,'Helvetica',muted,limit=190)
 text('Issued: '+cert['issued'][:10],x+95,64,8.5,'Helvetica',muted,limit=190)
 # Seal: decorative brand mark, not an accreditation claim.
 fill(navy);c.circle(cx,101,31,fill=1,stroke=0);c.setStrokeColor(gold);c.setLineWidth(1);c.circle(cx,101,27,fill=0,stroke=1);text('NAVO' if cert['issuer'].lower()=='internnavo' else initials,cx,105,10,'Helvetica-Bold',ivory,limit=46);text('ISSUED',cx,92,7,'Helvetica',pale,limit=45)
 url=base_url.rstrip('/')+'/verify/'+cert['id'];qr=qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M,border=4);qr.add_data(url);qr.make(fit=True);matrix=qr.get_matrix();sz=86;step=sz/len(matrix);qx=w-195;qy=66
 rect(qx,qy,sz,sz,colors.white);fill(navy)
 for i,row in enumerate(matrix):
  for j,on in enumerate(row):
   if on:c.rect(qx+j*step,qy+(len(matrix)-1-i)*step,step+.015,step+.015,fill=1,stroke=0)
 text('SCAN TO VERIFY',qx+sz/2,53,8,'Helvetica-Bold',darkgold,limit=100);c.linkURL(url,(qx,qy,qx+sz,qy+sz),relative=0)
 text('Credential ID: '+cert['id'],cx,50,8,'Helvetica',muted,limit=370)
 text(url,cx,38,7.5,'Helvetica',navy,limit=395);c.linkURL(url,(cx-200,35,cx+200,46),relative=0)
 c.showPage();c.save();return out.getvalue()
