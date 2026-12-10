"""Email-safe branded HTML. The database keeps plain text; render on send."""
from html import escape
from urllib.parse import urlsplit
import os

def public_https(value):
    try:
        p=urlsplit(value.strip()); host=p.hostname or ''
        if p.scheme=='https' and '.' in host and host not in ('127.0.0.1','localhost') and not host.endswith(('.local','.localhost','.test','.invalid')) and not p.username and not p.password and not p.query and not p.fragment:
            return value.strip().rstrip('/')
    except (ValueError,AttributeError): pass
    return ''

def destination(message,base):
    tab='certificates' if message.get('kind')=='certificate_unlocked' else 'internships'
    eid=str(message.get('enrollment',''))
    return base+'/dashboard?tab='+tab+('&enrollment='+eid if eid.isascii() and eid.isdecimal() else '') if base else ''

def render(message,brand='InternNavo'):
    kind=message.get('kind','test'); approval=kind=='application_approved'; certificate=kind=='certificate_unlocked'
    title='You’re in!' if approval else 'Your certificate is ready!' if certificate else 'Your notification preview'
    eyebrow='INTERNSHIP APPROVED' if approval else 'CERTIFICATE UNLOCKED' if certificate else 'INTERNNAVO • NOTIFICATION'
    base=public_https(os.getenv('EMAIL_PUBLIC_BASE_URL','') or os.getenv('APP_BASE_URL',''))
    logo=public_https(os.getenv('EMAIL_LOGO_URL','')) or (base+'/logo.png' if base else '')
    dashboard=destination(message,base)
    learning=base+'/skills' if base else ''
    lines=message.get('body','').split('\n\n'); paragraphs=''.join('<p style="margin:0 0 18px;line-height:1.65;color:#34415b">'+escape(line).replace('\n','<br>')+'</p>' for line in lines if line.strip() and line.strip()!=brand and not line.startswith('Open your dashboard:') and not line.startswith('Sign in to InternNavo and open My Internships.'))
    mark=f'<img src="{escape(logo,quote=True)}" width="40" height="40" alt="InternNavo logo" style="display:block;border:0;border-radius:10px;">' if logo else '<span style="font-size:28px;font-weight:bold;color:#5347df">N</span>'
    label='Open my internship' if approval else 'Claim my certificate' if certificate else 'Open InternNavo'
    cta=f'<table role="presentation" cellspacing="0" cellpadding="0"><tr><td bgcolor="#5347df" style="border-radius:8px"><a href="{escape(dashboard,quote=True)}" style="display:inline-block;color:#fff;font-weight:bold;padding:15px 25px;text-decoration:none">{label} &rarr;</a></td></tr></table><p style="margin:16px 0;font-size:13px;line-height:1.6;overflow-wrap:anywhere">Or open: <a href="{escape(dashboard,quote=True)}" style="color:#4338ca">{escape(dashboard)}</a></p><p style="font-size:14px"><a href="{escape(learning,quote=True)}" style="color:#4338ca">Explore Learning Skills</a></p>' if base else '<p style="font-size:14px;color:#49566d">Sign in to InternNavo and open My Internships. A public website address has not been configured yet.</p>'
    steps='<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f0efff;border-radius:12px;margin:20px 0"><tr><td style="padding:18px;line-height:1.7;color:#29245e"><strong>YOUR NEXT STEPS</strong><br>01 &nbsp; Download your offer letter and task guide<br>02 &nbsp; Learn the required skills<br>03 &nbsp; Submit three eligible projects</td></tr></table>' if approval else '<table role="presentation" width="100%" style="background:#eaf7f1;border-radius:12px;margin:20px 0"><tr><td style="padding:18px;color:#14543e;line-height:1.6"><strong>Share your achievement</strong><br>Claim your certificate, download the PDF and share its unique verification link.</td></tr></table>' if certificate else ''
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(message.get('subject','InternNavo'))}</title></head><body style="margin:0;background:#f2f3f9;font-family:Arial,Helvetica,sans-serif;color:#17213b"><table role="presentation" width="100%" cellspacing="0" cellpadding="0" bgcolor="#f2f3f9"><tr><td align="center" style="padding:28px 12px"><table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:600px;background:#fff;border-radius:18px;overflow:hidden;border:1px solid #e1e5ef"><tr><td bgcolor="#241c63" style="padding:24px 28px;color:#fff"><table role="presentation" cellspacing="0" cellpadding="0"><tr><td bgcolor="#ffffff" width="40" height="40" align="center" style="border-radius:10px">{mark}</td><td style="padding-left:12px;font-size:24px;font-weight:bold;color:#fff">{escape(brand)}</td></tr></table><p style="margin:30px 0 8px;color:#ddd8ff;font-size:12px;font-weight:bold;letter-spacing:2px">{eyebrow}</p><h1 style="margin:0;font-size:34px;line-height:1.15;color:#fff">{title}</h1><p style="margin:12px 0 0;color:#e1ddff;font-size:15px">Learn by doing. Build with purpose.</p></td></tr><tr><td style="padding:30px 28px;font-size:16px">{paragraphs}{steps}{cta}<p style="margin:24px 0 0;color:#34415b">Keep learning,<br><strong>The InternNavo team</strong></p></td></tr><tr><td bgcolor="#f8f9fd" style="padding:20px 28px;border-top:1px solid #e1e5ef;color:#59667c;font-size:12px;line-height:1.7">InternNavo · Virtual internship &amp; learning platform<br>This is an account-related notification. No reply is required.</td></tr></table></td></tr></table></body></html>'''


def plain(message):
    body=message.get('body','')
    base=public_https(os.getenv('EMAIL_PUBLIC_BASE_URL','') or os.getenv('APP_BASE_URL',''))
    if base:
        body='\n\n'.join(x for x in body.split('\n\n') if not x.startswith(('Open your dashboard:','Sign in to InternNavo and open My Internships.')))
        label='Claim your certificate' if message.get('kind')=='certificate_unlocked' else 'Open your internship'
        body+=f'\n\n{label}: {destination(message,base)}\nLearning Skills: {base}/skills'
    return body
