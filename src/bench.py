"""Offline recognition on original 16 kHz speech clips, with forced quiet spans."""
import re,wave,json,sys
import numpy as np
from pathlib import Path
from faster_whisper import WhisperModel
root=Path(__file__).resolve().parents[1]
def get(k):
    with wave.open(str(root/'audio'/(k+'.wav')),'rb') as f:
        assert f.getframerate()==16000 and f.getnchannels()==1
        return np.frombuffer(f.readframes(f.getnframes()),dtype='<i2').astype(np.float32)/32768
def decode(asr,x):
    seg,_=asr.transcribe(np.pad(x,(2400,3200)),language='en',beam_size=1,temperature=0,condition_on_previous_text=False,vad_filter=False)
    return ' '.join(s.text.strip() for s in seg).strip()
def run(model):
    asr=WhisperModel(model,device='cpu',compute_type='int8',cpu_threads=5)
    cache={};out=[]
    for f in json.loads((root/'fixtures.json').read_text()):
        x=get(f['base'])
        if f['base'] not in cache:cache[f['base']]=decode(asr,x)
        for gap in ([250,550,900,1450] if f['second'] else [0]):
            y=np.concatenate((x,np.zeros(16*gap,dtype=np.float32),get(f['id']))) if gap else x
            out.append(dict(id=f['id'],gap=gap,prefix=cache[f['base']],full=decode(asr,y) if gap else cache[f['base']]))
        if not f['second']: print(model,len(out),flush=True)
    (root/(model+'.json')).write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':run(sys.argv[1])
