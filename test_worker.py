import json, tempfile, unittest, types, sys
from pathlib import Path
from unittest.mock import patch
import worker as w
class QueueTest(unittest.TestCase):
    def test_roundtrip(self):
        media=b'fake authorized test audio'
        meta={'permission_confirmed':True,'permission_basis':'Own synthetic test','source_id':'own-1','source_url':'https://example.com/own','title':'Synthetic recording'}
        data={w.IN_ID:{'test.mp3':media,'test.mp3.json':json.dumps(meta).encode()},w.OUT_ID:{}}
        def listing(folder): return {k:{'Name':k,'Size':len(v)} for k,v in data[folder].items()}
        def fetch(folder,name,path): path.write_bytes(data[folder][name])
        def upload(path,name): data[w.OUT_ID][name]=path.read_bytes()
        class Model:
            def __init__(self,*args,**kw): pass
            def transcribe(self,*args,**kw): return [types.SimpleNamespace(text='Synthetic test',start=1,end=3)],None
        with patch.object(w,'listing',listing),patch.object(w,'fetch',fetch),patch.object(w,'upload',upload),patch.object(w.subprocess,'run',return_value=types.SimpleNamespace(returncode=0,stdout=b'10')),patch.dict(sys.modules,{'faster_whisper':types.SimpleNamespace(WhisperModel=Model)}):
            w.run(); assert json.loads(data[w.OUT_ID]['studio-status.json'])['count']==1
            w.run(); assert json.loads(data[w.OUT_ID]['studio-status.json'])['count']==1
            data[w.OUT_ID].pop('studio-status.json'); w.run(); assert json.loads(data[w.OUT_ID]['studio-status.json'])['count']==1
            data[w.IN_ID]['unauthorized.mp3']=b'different'; data[w.IN_ID]['unauthorized.mp3.json']=json.dumps(dict(meta,permission_confirmed=False,source_id='own-2')).encode()
            w.run(); assert json.loads(data[w.OUT_ID]['studio-status.json'])['count']==1
if __name__=='__main__': unittest.main()
