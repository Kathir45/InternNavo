"""Check local Brevo configuration. Only --send-test sends an email."""
import argparse, os, re, json, urllib.request
import server
import notifications

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--send-test',action='store_true',help='Send one test email to an address you control')
    parser.add_argument('--template',choices=['application_approved','certificate_unlocked'],default='application_approved',help='Choose which branded notification to test')
    args=parser.parse_args()
    if not notifications.enabled():
        print('Brevo not configured. Set BREVO_API_KEY and BREVO_SENDER_EMAIL in .env.');return 1
    sender=os.environ['BREVO_SENDER_EMAIL'].strip()
    print('Configured sender:',sender)
    if not args.send_test:
        try:
            req=urllib.request.Request('https://api.brevo.com/v3/account',headers={'api-key':os.environ['BREVO_API_KEY'].strip(),'accept':'application/json'})
            with urllib.request.urlopen(req,timeout=15) as response: json.load(response)
            print('Account API reachable. Sender and actual email delivery are not tested. Run with --send-test.');return 0
        except Exception as exc:
            print(notifications.safe_error(exc));print('Account endpoint may require additional permissions; a send-only key can be tested with --send-test.');return 1
    recipient=input('Test recipient email (an address you control): ').strip()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',recipient):print('Invalid email address.');return 1
    try:
        mid=notifications.send({'kind':args.template,'recipient':recipient,'subject':server.BRAND+' — '+args.template.replace('_',' ')+' (test)','body':'Hello Student,\n\nThis is a test preview of your internship notification. No student record or milestone was modified.'},server.BRAND)
        print('Brevo accepted the test email. Message ID:',mid);print('Check your inbox, spam folder and Brevo transactional logs.');return 0
    except Exception as exc:
        print(notifications.safe_error(exc));return 1
if __name__=='__main__':raise SystemExit(main())
