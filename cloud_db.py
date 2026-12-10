"""Small PostgreSQL adapter for the application's existing, fixed SQL statements.
All connections use a private schema and transaction-pooler compatible settings.
"""
import os,re,sqlite3

class Row(dict):
 def __getitem__(self,key):
  if isinstance(key,int):return tuple(self.values())[key]
  return super().__getitem__(key)

def row_factory(cursor):
 names=[col.name for col in cursor.description] if cursor.description else []
 return lambda values:Row(zip(names,values))

def translate(query):
 q=query.strip()
 if q.upper()=='BEGIN IMMEDIATE':return 'SELECT pg_advisory_xact_lock(48075801)'
 ignore=bool(re.match(r'INSERT OR IGNORE INTO ',q,re.I))
 if ignore:q=re.sub(r'^INSERT OR IGNORE INTO ','INSERT INTO ',q,flags=re.I)+' ON CONFLICT DO NOTHING'
 replace=re.match(r'INSERT OR REPLACE INTO (settings|roadmaps|resource_fetches) VALUES\s*\(',q,re.I)
 if replace:
  table=replace[1].lower(); q=re.sub(r'^INSERT OR REPLACE INTO ','INSERT INTO ',q,flags=re.I)
  q+= {'settings':' ON CONFLICT (key) DO UPDATE SET value=excluded.value','roadmaps':' ON CONFLICT (user_id) DO UPDATE SET fingerprint=excluded.fingerprint,content=excluded.content','resource_fetches':' ON CONFLICT (skill) DO UPDATE SET fetched_at=excluded.fetched_at'}[table]
 if re.match(r'INSERT OR ',q,re.I):raise ValueError('Unsupported SQL')
 # Only fixed source SQL is translated; no user data is interpolated.
 q=q.replace('?','%s')
 auto=bool(re.match(r'INSERT INTO users\(name,email,password(?:,supabase_uid)?\) VALUES',q,re.I))
 if auto:q+=' RETURNING id'
 return q

class Cursor:
 def __init__(self,cur,lastrowid=None):self.cur=cur;self.lastrowid=lastrowid
 @property
 def rowcount(self):return self.cur.rowcount
 def fetchone(self):return self.cur.fetchone()
 def __iter__(self):return iter(self.cur)

class Connection:
 def __init__(self,dsn):
  import psycopg
  self.driver=psycopg
  self.conn=psycopg.connect(dsn,prepare_threshold=None,connect_timeout=8,sslmode='require',row_factory=row_factory)
 def start(self):
  self.conn.execute('SET LOCAL search_path TO internnavo, pg_catalog')
  self.conn.execute("SET LOCAL lock_timeout = '8s'")
  self.conn.execute("SET LOCAL statement_timeout = '15s'")
 @property
 def in_transaction(self):return self.conn.info.transaction_status!=self.driver.pq.TransactionStatus.IDLE
 def execute(self,q,args=()):
  try:
   if not self.in_transaction:self.start()
   sql=translate(q); cur=self.conn.execute(sql,args)
   last=cur.fetchone()[0] if sql.endswith(' RETURNING id') else None
   return Cursor(cur,last)
  except self.driver.IntegrityError as e:raise sqlite3.IntegrityError('Duplicate or invalid database record') from e
  except self.driver.Error as e:raise sqlite3.OperationalError('PostgreSQL operation failed') from e
 def __enter__(self):return self
 def __exit__(self,typ,val,tb):
  if typ is None:self.conn.commit()
  else:self.conn.rollback()
 def close(self):self.conn.close()

def connect():
 import psycopg
 try:return Connection(os.environ['DATABASE_URL'])
 except psycopg.Error as e:raise sqlite3.OperationalError('PostgreSQL connection failed') from e
