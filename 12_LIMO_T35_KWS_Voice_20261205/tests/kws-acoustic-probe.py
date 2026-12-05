import wave,numpy as np,sherpa_onnx,time,json,subprocess
from pathlib import Path
import argparse
parser=argparse.ArgumentParser()
parser.add_argument('--espeak',required=True,help='espeak-ng binary path')
parser.add_argument('--output',type=Path,default=Path('/tmp/limo-kws-probe'))
parser.add_argument('--threshold',type=float,default=.25)
parser.add_argument('--score',type=float,default=1.5)
args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
r=Path('models/kws');m=lambda p:str(r/f'{p}-epoch-12-avg-2-chunk-16-left-64.int8.onnx')
k=sherpa_onnx.KeywordSpotter(tokens=str(r/'tokens.txt'),encoder=m('encoder'),decoder=m('decoder'),joiner=m('joiner'),keywords_file='config/kws-keywords.txt',num_threads=1,provider='cpu',keywords_threshold=args.threshold,keywords_score=args.score)
results=[]
for text in ['小蒋','小蔣','你好小蒋','我要去藥局','正確','你好']:
 for speed in ([100,160,200] if '小' in text else [160]):
  filename=str(args.output/'probe.wav')
  subprocess.run([args.espeak,'-v','cmn','-s',str(speed),'-w',filename,text],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  w=wave.open(filename);a=np.frombuffer(w.readframes(w.getnframes()),dtype='<i2').astype(np.float32)/32768
  v=np.interp(np.arange(int(len(a)*16000/w.getframerate()))*w.getframerate()/16000,np.arange(len(a)),a).astype(np.float32);v=np.concatenate([np.zeros(8000,dtype=np.float32),v,np.zeros(24000,dtype=np.float32)])
  s=k.create_stream();found=[];started=time.monotonic()
  for off in range(0,len(v),8000):
   s.accept_waveform(16000,v[off:off+8000])
   while k.is_ready(s):
    k.decode_stream(s);result=k.get_result(s)
    if result:found.append(result);k.reset_stream(s)
  item={'text':text,'espeak_speed':speed,'detected':found,'audio_seconds':round(len(v)/16000,2),'decode_ms':round((time.monotonic()-started)*1000,2)}
  print(item,flush=True);results.append(item)
(args.output/'acoustic-results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
