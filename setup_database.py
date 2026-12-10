"""Initialize a private PostgreSQL schema, optionally copy a STOPPED SQLite database.
No credentials or student data are printed. Refuses to overwrite populated tables.
"""
import os,sys,argparse,sqlite3,getpass,time
from pathlib import Path
from contextlib import closing
import psycopg
from psycopg import sql
from config_loader import load_env
import server as core
TABLES=['users','enrollments','submissions','progress','certificates','payments','payment_issues','manual_payment_audit','events','roadmaps','settings','email_outbox','discovered','resource_fetches','issuer_rebrand_history']
IDENTITIES=['users','enrollments','submissions','payment_issues','email_outbox']

def setup(dsn,source=None,reset_admin=False):
    with psycopg.connect(dsn,prepare_threshold=None,sslmode='require',connect_timeout=10) as c:
        c.execute((core.BASE/'schema.sql').read_text(),prepare=False)
        c.execute('SELECT pg_advisory_xact_lock(48075801)')
        if source:
            if any(c.execute(sql.SQL('SELECT EXISTS(SELECT 1 FROM {})').format(sql.Identifier(t))).fetchone()[0] for t in TABLES+['sessions']):
                raise RuntimeError('Destination is not empty. Use a new database; no records were overwritten.')
            with closing(sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True)) as old:
                old.row_factory=sqlite3.Row
                old.execute('BEGIN')
                if old.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise RuntimeError('Source integrity check failed')
                old_tables={r[0] for r in old.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                for table in TABLES:
                    if table not in old_tables:raise RuntimeError('Source missing expected table: '+table)
                    dest_cols=[r[0] for r in c.execute("SELECT column_name FROM information_schema.columns WHERE table_schema='internnavo' AND table_name=%s",(table,))]
                    cols=[r[1] for r in old.execute('PRAGMA table_info('+table+')')]
                    if not set(cols)<=set(dest_cols):raise RuntimeError('Source schema mismatch: '+table)
                    stmt=sql.SQL('INSERT INTO {} ({}) VALUES ({})').format(sql.Identifier(table),sql.SQL(',').join(map(sql.Identifier,cols)),sql.SQL(',').join(sql.Placeholder() for _ in cols))
                    count=0
                    for row in old.execute('SELECT * FROM '+table):
                        c.execute(stmt,tuple(row));count+=1
                    if c.execute(sql.SQL('SELECT count(*) FROM {}').format(sql.Identifier(table))).fetchone()[0]!=count:raise RuntimeError('Row count mismatch: '+table)
                    print(f'{table}: {count} rows copied')
                for table in IDENTITIES:
                    maxid=c.execute(sql.SQL('SELECT max(id) FROM {}').format(sql.Identifier(table))).fetchone()[0]
                    if maxid:c.execute('SELECT setval(pg_get_serial_sequence(%s,%s),%s,true)',('internnavo.'+table,'id',maxid))
                # Existing session cookies are intentionally not migrated. Students sign in again.
                c.execute("UPDATE email_outbox SET status='failed',last_error='Interrupted before migration; check Brevo logs before retry.' WHERE status='sending'")
        email=os.getenv('ADMIN_EMAIL','').strip().lower(); password=os.getenv('ADMIN_PASSWORD','')
        if not c.execute("SELECT 1 FROM users WHERE role='admin' LIMIT 1").fetchone():
            if not email:email=input('New administrator email: ').strip().lower()
            if not password:password=getpass.getpass('New administrator password (12+ characters): ')
            if not email or len(password)<12 or password=='change-this-to-a-long-unique-password':raise RuntimeError('Set valid ADMIN_EMAIL and ADMIN_PASSWORD first.')
            c.execute("INSERT INTO users(name,email,password,role) VALUES(%s,%s,%s,'admin')",('Administrator',email,core.pw(password)))
        if reset_admin:
            target=input('Administrator email to reset: ').strip().lower()
            new=getpass.getpass('New administrator password (12+ characters): ')
            if len(new)<12 or len(new)>128 or new=='change-this-to-a-long-unique-password':raise RuntimeError('Choose a new strong password.')
            if new!=getpass.getpass('Confirm new password: '):raise RuntimeError('Passwords did not match.')
            admin=c.execute("SELECT id FROM users WHERE email=%s AND role='admin'",(target,)).fetchone()
            if not admin:raise RuntimeError('Administrator not found.')
            c.execute('UPDATE users SET password=%s WHERE id=%s',(core.pw(new),admin[0]))
            c.execute('DELETE FROM sessions WHERE user_id=%s',(admin[0],))
    print('Database setup committed. Sign in again; existing passwords remain valid unless reset.')

def main():
    p=argparse.ArgumentParser();p.add_argument('--from-sqlite',type=Path);p.add_argument('--reset-admin-password',action='store_true');args=p.parse_args()
    if args.from_sqlite and not args.from_sqlite.is_file():p.error('SQLite file does not exist')
    dsn=os.getenv('DATABASE_URL') or getpass.getpass('Supabase PostgreSQL connection string: ')
    if not dsn:raise SystemExit('Database connection string required')
    try:setup(dsn,args.from_sqlite,args.reset_admin_password)
    except Exception as exc:
        # Safe, specific migration errors only; no database driver messages with secrets.
        print('Setup rolled back: '+(str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__),file=sys.stderr);raise SystemExit(1)
if __name__=='__main__':main()
