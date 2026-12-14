"""Private Drive queue to timestamped text. No media downloading from video sites."""
import hashlib, json, os, re, subprocess, tempfile
from pathlib import Path
from datetime import datetime, timezone

IN_ID = '1YV3mN_b061xOMLDSwSkK7rZ3kFLQ0JVQ'
OUT_ID = '1_ndAH1iA55VlRqpatTCJ00LKBjwMVgqr'
MAX_BYTES = 1_000_000_000
MAX_SECONDS = 7200
EXTS = {'.mp3','.wav','.m4a','.mp4','.mkv','.flac','.ogg','.webm'}
SAFE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_. -]{0,180}\Z')
TRANSCRIPT = re.compile(r'transcript-[a-f0-9]{16}\.txt\Z')

def now(): return datetime.now(timezone.utc).isoformat()
def rc(folder, *args):
    p = subprocess.run(['rclone', '--drive-root-folder-id', folder, *args], capture_output=True, timeout=600)
    if p.returncode: raise RuntimeError('Drive operation failed; verify authorization and folder access.')
    return p.stdout

def listing(folder):
    rows = json.loads(rc(folder, 'lsjson', 'studio:', '--files-only', '--max-depth', '1'))
    result = {}
    for r in rows:
        name = r['Name']
        if name in result: raise RuntimeError('Duplicate filenames in Drive; remove or rename duplicates.')
        result[name] = r
    return result

def fetch(folder, name, path): rc(folder, 'copyto', 'studio:'+name, str(path))
def upload(path, name): rc(OUT_ID, 'copyto', str(path), 'studio:'+name)
def valid_meta(m):
    return isinstance(m,dict) and m.get('permission_confirmed') is True and all(isinstance(m.get(k),str) and m[k].strip() for k in ('permission_basis','source_id','source_url','title')) and m['source_url'].startswith('https://') and len(m['source_id']) <= 256 and all('\n' not in m[k] and '\r' not in m[k] for k in ('source_id','source_url','title'))

def hashfile(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()

def clock(sec):
    n=int(sec); return f'{n//3600:02}:{n//60%60:02}:{n%60:02}'

def make_text(p, meta, digest, transcribe):
    segments, _ = transcribe(str(p), vad_filter=True, beam_size=3)
    lines=[]; speech=0.0
    for s in segments:
        t=s.text.strip()
        if t:
            speech+=max(0,s.end-s.start); lines.append(f'[{clock(s.start)}–{clock(s.end)}] {t}')
    if not lines: raise ValueError('No speech detected.')
    filename='transcript-'+digest[:16]+'.txt'
    row={'file':filename,'sha256':digest,'source_id':meta['source_id'],'title':meta['title'],'source_url':meta['source_url'],'speech_seconds':round(speech,1),'created':now()}
    text='\n'.join([f'Title: {meta["title"]}',f'Source: {meta["source_url"]}',f'Source ID: {meta["source_id"]}',f'Generated: {row["created"]}','Speaker labels: unverified; guests and game audio may be included.','','\n'.join(lines),''])
    return row,text

def run():
    if os.getenv('STUDIO_ENABLED') != 'true' and os.getenv('GITHUB_EVENT_NAME') == 'schedule':
        print('Scheduled processing disabled.'); return
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td); out=listing(OUT_ID); inputs=listing(IN_ID)
        rows={}
        # Import existing valid local-worker manifests; recover cloud-worker metadata after interrupted uploads.
        if 'studio-status.json' in out:
            fetch(OUT_ID,'studio-status.json',tmp/'status.json')
            previous=json.loads((tmp/'status.json').read_text())
            for row in previous.get('files',[]):
                if isinstance(row,dict) and TRANSCRIPT.fullmatch(str(row.get('file',''))) and row['file'] in out and out[row['file']]['Size']>0:
                    rows[row['file']]=row
        for name in out:
            if name.endswith('.txt.meta.json') and TRANSCRIPT.fullmatch(name[:-10]) and name[:-10] in out and out[name[:-10]]['Size']>0:
                fetch(OUT_ID,name,tmp/'row.json'); row=json.loads((tmp/'row.json').read_text())
                if row.get('file')==name[:-10]: rows[row['file']]=row
        def publish_status():
            values=list(rows.values()); speech=sum(float(r.get('speech_seconds',0)) for r in values)
            status={'updated':now(),'count':len(values),'speech_minutes':round(speech/60,1),'target_files':5,'target_speech_minutes':90,'files':values}
            p=tmp/'studio-status.json'; p.write_text(json.dumps(status,ensure_ascii=False,indent=2)); upload(p,p.name)
        known_ids={r.get('source_id') for r in rows.values()}; known_hashes={r.get('sha256') for r in rows.values()}
        selected=False
        for name, f in sorted(inputs.items()):
            if not SAFE.fullmatch(name) or Path(name).suffix.lower() not in EXTS or not 0<f['Size']<=MAX_BYTES: continue
            side=name+'.json'
            if side not in inputs or not 0<inputs[side]['Size']<=16384: continue
            fetch(IN_ID,side,tmp/'permission.json')
            try: meta=json.loads((tmp/'permission.json').read_text())
            except (ValueError,UnicodeError): continue
            if not valid_meta(meta) or meta['source_id'] in known_ids: continue
            media=tmp/('recording'+Path(name).suffix.lower()); fetch(IN_ID,name,media)
            digest=hashfile(media)
            if digest in known_hashes: continue
            selected=True
            p=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','default=noprint_wrappers=1:nokey=1',str(media)],capture_output=True,timeout=60)
            try: duration=float(p.stdout.strip()) if p.returncode==0 else 0
            except ValueError: duration=0
            if not 0<duration<=MAX_SECONDS: raise ValueError('Recording duration unavailable or exceeds two hours; remove it from the queue or split into authorized excerpts with unique source IDs.')
            from faster_whisper import WhisperModel
            model=WhisperModel('small.en',device='cpu',compute_type='int8',cpu_threads=2)
            row,text=make_text(media,meta,digest,model.transcribe)
            output=tmp/row['file']; output.write_text(text,encoding='utf-8')
            metadata=tmp/(row['file']+'.meta.json'); metadata.write_text(json.dumps(row,ensure_ascii=False))
            # Metadata first, transcript second: interrupted runs can safely retry same deterministic path.
            upload(metadata,metadata.name); upload(output,output.name)
            rows[row['file']]=row
            break
        publish_status()
        print('One transcript completed.' if selected else 'No eligible new recordings.')
        print(f'Completed transcript count: {len(rows)}')

if __name__=='__main__':
    try: run()
    except Exception as e:
        # No source title, private file name, raw service response or transcript in logs.
        print('Worker failed:', type(e).__name__)
        if isinstance(e,RuntimeError) and str(e).startswith(('Drive operation','Duplicate filenames')): print(str(e))
        if isinstance(e,ValueError) and str(e).startswith(('Recording duration','No speech')): print(str(e))
        raise SystemExit(1)
