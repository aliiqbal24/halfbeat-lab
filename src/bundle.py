"""Build the offline browser recording from inspectable recognition receipts."""
from pathlib import Path
import wave,json,array,sys
p=Path(__file__).resolve().parents[1]
def read(n):return json.loads((p/(n+'.json')).read_text())
def envelope(name):
 with wave.open(str(name),'rb') as w:
  samples=array.array('h',w.readframes(w.getnframes()))
  if sys.byteorder!='little':samples.byteswap()
 bins=[max(map(abs,samples[a:a+160])) for a in range(0,len(samples),160)]
 return dict(seconds=len(samples)/16000,env=[round(100*x/max(bins)) for x in bins])
data={'vad':read('vad'),'models':{},'audio':{f.stem:envelope(f) for f in sorted((p/'audio').glob('*.wav'))},'cases':read('fixtures')}
for name in sys.argv[1:] or ['tiny.en','small.en']:
 rows=read(name)
 expected=[(row['id'],gap) for row in data['cases'] for gap in ([250,550,900,1450] if row['second'] else [0])]
 assert len(rows)==234 and [(r['id'],r['gap']) for r in rows]==expected
 data['models'][name]=rows
(p/'recordings.js').write_text('const recordings='+json.dumps(data,separators=(',',':'))+';\n')
