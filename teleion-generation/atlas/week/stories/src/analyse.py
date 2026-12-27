"""Measure speech gaps and the original instrumental's low and high transients."""
import numpy as np,wave,os,json
from pathlib import Path
root=Path(__file__).resolve().parents[1]
def read(name):
 w=wave.open(str(root/'work'/(name+'.wav')),'rb');assert w.getframerate()==48000 and w.getsampwidth()==2
 return np.frombuffer(w.readframes(w.getnframes()),dtype='<i2').reshape((-1,w.getnchannels())).mean(axis=-1)/32768
for n in ('lens-voice0','lens-voice1','spots-voice0-number','spots-voice1'):
 x=read(n)
 d=10*np.log10(1.e-12+(x.reshape(-1,960)**2).mean(axis=1))
 m=d.max()-30
 bins=np.where(d>m)[0];print(n,round(m,1),'dB',[(round(float(r[0]/50),2),round(float((r[-1]+1)/50),2)) for r in np.split(bins,np.where(np.diff(bins)>12)[0]+1) if len(r)>1])
x=read('nightline')
def norm(y):
 return np.clip((y-np.percentile(y,12))/max(np.percentile(y,97)-np.percentile(y,12),1.e-6),0,1)
t=np.arange(0,len(x),800)
span=3840
s=np.pad(x,span//2)
f=np.fft.rfftfreq(span,1/48000)
e=np.abs(np.fft.rfft(np.stack([s[i:i+span] for i in t])*np.hanning(span),axis=1))
bass=norm(np.sqrt(np.sum(e[:,(f>=35)&(f<=119)]**2,axis=1)))
hat=norm(np.sqrt(np.sum(e[:,(f>=5100)&(f<=16000)]**2,axis=1)))
flux=norm(np.maximum(np.diff(np.sqrt(e),axis=0,prepend=0),0).sum(axis=1))
beat=(np.clip(bass-.7*np.concatenate([np.zeros(6),bass[:-6]]),0,1)*.56+.44*flux)
hits=np.where((beat[1:-1]>=beat[:-2])&(beat[1:-1]>beat[2:])&(beat[1:-1]>.61))[0]+1
print('transient times',np.round(hits/60,2)[:48])
out=dict(fps=60,samples=np.round(np.stack([bass,hat,flux,beat],axis=1),3).tolist())
(root/'assets/pulse.json').write_text(json.dumps(out,separators=(',',':')))
