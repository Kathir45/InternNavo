"""Shared catalogue plus approved YouTube resources; no browser API keys."""
import os,re,time,hashlib,urllib.parse
from catalog import RESOURCES,PROGRAMS
VIDEO_ID=re.compile(r'[A-Za-z0-9_-]{11}\Z')
MAX_AGE=29*86400

def video_id(url):
    p=urllib.parse.urlsplit(url)
    v=urllib.parse.parse_qs(p.query).get('v',[''])[0]
    return v if p.scheme=='https' and p.hostname=='www.youtube.com' and p.path=='/watch' and VIDEO_ID.fullmatch(v) else ''

def doc_hosts():
    # Only catalogue hosts explicitly approved for framing by the operator.
    allowed={urllib.parse.urlsplit(url).hostname for group in RESOURCES.values() for _,url,t in group if t!='Video search'}
    return sorted(allowed & set(os.getenv('EMBED_DOCUMENT_HOSTS','').lower().replace(',',' ').split()))

def catalog(c):
    hosts=set(doc_hosts()); cutoff=int(time.time())-MAX_AGE
    data={s:[{'title':t,'url':u,'type':k,'embed':u if k!='Video search' and urllib.parse.urlsplit(u).hostname in hosts and urllib.parse.urlsplit(u).scheme=='https' else ''} for t,u,k in items] for s,items in RESOURCES.items()}
    for row in c.execute("SELECT skill,title,url FROM discovered WHERE status='approved' AND fetched_at>=? ORDER BY title",(cutoff,)):
        skill,title,url=(row[0],row[1],row[2]); v=video_id(url)
        if skill in data and v:data[skill].append({'title':title,'url':url,'type':'YouTube','embed':'https://www.youtube-nocookie.com/embed/'+v})
    return data

def store(c,skill,item,approve=False):
    v=item.get('id',{}).get('videoId','')
    if not VIDEO_ID.fullmatch(v):return False
    title=str(item.get('snippet',{}).get('title','')).strip()[:250]
    if not title:return False
    url='https://www.youtube.com/watch?v='+v
    existing=c.execute('SELECT id,status FROM discovered WHERE skill=? AND url=?',(skill,url)).fetchone()
    if existing:
        status='approved' if approve and existing[1]=='pending' else existing[1]
        c.execute('UPDATE discovered SET title=?,status=?,fetched_at=? WHERE id=?',(title,status,int(time.time()),existing[0]))
    else:
        key=v if not c.execute('SELECT 1 FROM discovered WHERE id=?',(v,)).fetchone() else v+'-'+hashlib.sha256(skill.encode()).hexdigest()[:12]
        c.execute('INSERT INTO discovered(id,skill,title,url,status,fetched_at) VALUES(?,?,?,?,?,?)',(key,skill,title,url,'approved' if approve else 'pending',int(time.time())))
    return True

def discover(skill,http_json,max_results=5):
    q=urllib.parse.urlencode({'part':'snippet','type':'video','videoEmbeddable':'true','videoSyndicated':'true','maxResults':max_results,'q':skill+' beginner full course tutorial','relevanceLanguage':'en','safeSearch':'strict'})
    return http_json('https://www.googleapis.com/youtube/v3/search?'+q,headers={'x-goog-api-key':os.environ['YOUTUBE_API_KEY']}).get('items',[])


def expire(c):
    return c.execute("DELETE FROM discovered WHERE fetched_at<?",(int(time.time())-MAX_AGE,)).rowcount
