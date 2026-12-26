"""Measure model-detected quiet spanning each injected conversational break."""
from bench import get,root
from faster_whisper.vad import get_speech_timestamps,VadOptions
import numpy as np,json
out=[]
for f in json.loads((root/'fixtures.json').read_text()):
    first=get(f['base'])
    for gap in ([250,550,900,1450] if f['second'] else [0]):
        signal=np.concatenate([first,np.zeros(16*gap,'f'),get(f['id'])]) if gap else first
        windows=get_speech_timestamps(np.pad(signal,(0,8000)),VadOptions(min_speech_duration_ms=64,min_silence_duration_ms=50,speech_pad_ms=0))
        split=len(first)+gap*8
        spans=[(int(w['start']),int(w['end'])) for w in windows]
        # This is an offline probe of the targeted pause only. Other pauses ignored.
        candidates=[(b,c) for (_,b),(c,_) in zip(spans,spans[1:]) if b<=split<=c]
        if not gap:quiet=0;edge=len(first)
        elif candidates:edge,next_start=candidates[0];quiet=(next_start-edge)//16
        elif any(a<=split<=b for a,b in spans):quiet=0;edge=len(first)
        else:quiet=None;edge=len(first)
        out.append(dict(id=f['id'],gap=gap,quiet=quiet,edge=edge/16000,spans=spans))
(root/'vad.json').write_text(json.dumps(out,indent=2)+'\n')
