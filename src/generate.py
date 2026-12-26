"""Build paired synthetic turn fixtures. Only use original fictional text."""
import os, wave, json, subprocess
import numpy as np
from pathlib import Path
from kokoro_onnx import Kokoro
root=Path(__file__).resolve().parents[1]
models=Path(os.environ['MODEL_HOME'])
tts=Kokoro(str(models/'kokoro-v1.0.onnx'),str(models/'voices-v1.0.bin'))
items=[
 ('Book my ride for Tuesday.', 'Tuesday','Sorry, Thursday.', 'Thursday', 'Wait, cancel that.', 'Thanks for your help.'),
 ('I can come in on Wednesday.', 'Wednesday', 'Actually, make it Friday.', 'Friday', 'No, hold off on that.', 'That would be great.'),
 ('Schedule the pickup for Monday.', 'Monday','I meant Sunday.', 'Sunday', 'Wait, do not book it.', 'Same place as usual.'),
 ('Save me a spot for Sunday.', 'Sunday','No, Saturday instead.', 'Saturday','On second thought, cancel.', 'Thank you.'),
 ('Could you book a slot on Friday?', 'Friday','Make that Monday, please.', 'Monday','Never mind.', 'That works for me.'),
 ('Put me down for Thursday.', 'Thursday','Sorry, I meant Tuesday.', 'Tuesday','Actually, forget it.', 'That is perfect.')]
voices=['af_heart','am_michael','bf_emma']
root.joinpath('audio').mkdir(exist_ok=True)
def speak(text,v):
    x,rate=tts.create(text,voice=v,speed=1.0,lang='en-gb' if v.startswith('b') else 'en-us')
    x=np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-f','f32le','-ar',str(rate),'-ac','1','-i','-','-f','s16le','-ar','16000','-ac','1','-'],input=x.astype('<f4').tobytes()),'<i2')
    idx=np.flatnonzero(abs(x.astype(float))>230)
    return x[idx[0]:idx[-1]+1]
def save(name,x):
    with wave.open(str(root/'audio'/(name+'.wav')),'wb') as f:
        f.setnchannels(1); f.setframerate(16000); f.setsampwidth(2); f.writeframes(x.astype('<i2').tobytes())
data=[]
for i,(first,start,edit,other,stop,extra) in enumerate(items):
 for j,v in enumerate(voices):
    key=chr(65+i)+str(j+1)
    x=speak(first,v)
    save(key,x)
    for what,text,want in [('correct',edit,other),('cancel',stop,'hold'),('affirm',extra,start),('end','',start)]:
        name=key+'-'+what
        if text: save(name,speak(text,v))
        data.append(dict(id=name,base=key,voice=v,first=first,start=start,kind=what,second=text,expected=want))
    print(key,flush=True)
(root/'fixtures.json').write_text(json.dumps(data,indent=2)+'\n')
