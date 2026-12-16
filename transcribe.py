"""Offline MLX transcription. Never hand a known truncated transcript to the cutter."""
import sys,json,os
from pathlib import Path
import numpy as np
from mlx_qwen3_asr.audio import load_audio_np
from mlx_qwen3_asr.chunking import split_audio_into_chunks
from mlx_qwen3_asr.session import Session

def scan(sess, path, hot=''):
    audio=load_audio_np(str(path))
    sr=16000
    log=[]
    def step(y,off,depth=0):
        r=sess.transcribe(y,language='Chinese',context=hot,return_timestamps=True)
        segs=r.segments or []
        dur=len(y)/sr
        last=segs[-1]['end'] if segs else 0
        tail=y[int((last+.35)*sr):]
        loud=len(tail)>sr and np.mean(np.abs(tail)>.012)>.06
        suspect=r.finish_reason in ('repetition','length') or r.truncated or (dur-last>2 and loud)
        if suspect and dur>=4 and depth<4:
            i=min(range(int(len(y)*.26),int(len(y)*.72),320), key=lambda j:np.mean(y[j-1200:j+1200]**2))
            log.append([round(off,3),round(dur,3),r.finish_reason,round(last,3)])
            return step(y[:i],off,depth+1)+step(y[i:],off+i/sr,depth+1)
        items=[]
        for z in segs:
            a,b=float(z['start']),float(z['end'])
            if a<0 or a>dur+.1 or b<a or b>dur+.25: suspect=True
            a=max(0,min(a,dur));b=max(a,min(b,dur))
            items.append([round(off+a,4),round(off+b,4),z['text']])
        return [dict(a=off,b=off+dur,text=r.text,words=items,risk=bool(suspect or (not items and loud)))]
    chunks=split_audio_into_chunks(audio,sr=sr)
    out=[]
    for i,(ca,off) in enumerate(chunks,1):
        print(f'千问听写  {i} / {len(chunks)}',flush=True)
        out+=step(ca,float(off))
    return dict(blocks=out,retries=log,length=len(audio)/sr)

if __name__=='__main__':
    sess=Session('Qwen/Qwen3-ASR-1.7B')
    for arg in sys.argv[1:]:
        p=Path(arg)
        result=scan(sess,p,os.getenv('AROLL_TERMS',''))
        p.with_suffix('.asr.json').write_text(json.dumps(result,ensure_ascii=False))
