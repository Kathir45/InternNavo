"""Optional read-only connectivity checks. Does not register accounts or generate AI content."""
import os,json,urllib.request,urllib.error,urllib.parse
import server

def check(name,url,headers):
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=10) as r:
            data=json.load(r)
        print(name+': reachable')
        return data
    except urllib.error.HTTPError as e: print(f'{name}: HTTP {e.code}; check key, API enablement, and quotas.')
    except (OSError,ValueError): print(name+': could not connect or parse response.')
    return None

if __name__=='__main__':
    key=os.getenv('GEMINI_API_KEY')
    if key:
        data=check('Gemini','https://generativelanguage.googleapis.com/v1beta/models?pageSize=100',{'x-goog-api-key':key})
        if data:
            model=os.getenv('GEMINI_MODEL','')
            supported=[m['name'].removeprefix('models/') for m in data.get('models',[]) if 'generateContent' in m.get('supportedGenerationMethods',[])]
            print('Configured model listed:',model in supported)
            if model not in supported: print('Available generation models (verify free tier in AI Studio):',', '.join(supported))
    else: print('Gemini: not configured')
    key=os.getenv('YOUTUBE_API_KEY')
    if key: check('YouTube','https://www.googleapis.com/youtube/v3/videos?part=id&id=jNQXAC9IVRw',{'x-goog-api-key':key})
    else: print('YouTube: not configured')
    url=os.getenv('SUPABASE_URL','').rstrip('/'); key=os.getenv('SUPABASE_PUBLISHABLE_KEY') or os.getenv('SUPABASE_ANON_KEY')
    u=urllib.parse.urlsplit(url)
    if key and u.scheme=='https' and u.hostname and u.hostname.endswith('.supabase.co') and not u.username and not u.port and not u.path and not u.query and not u.fragment:
        check('Supabase Auth',url+'/auth/v1/settings',{'apikey':key})
    else: print('Supabase Auth: not configured or invalid URL')
