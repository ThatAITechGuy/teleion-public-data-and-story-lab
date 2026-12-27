"""Production audio. All source cues are original Sound masters. No network or downloading."""
from pathlib import Path as P
import subprocess,math,sys,json,struct
A=P('audio');W=P('work');A.mkdir(exist_ok=True)
def call(argv):
 p=subprocess.run(['nice','-n','12','ffmpeg','-nostdin','-hide_banner','-nostats','-y','-filter_complex_threads','1']+list(map(str,argv)),capture_output=True,text=True)
 if p.returncode:raise RuntimeError(p.stderr[-1150:])
 return p.stderr
def make(inputs,f,out,bits='pcm_s24le'):
 return call(sum((['-i',i] for i in inputs),[])+['-filter_complex',f+'[out]','-map','[out]','-ar','48000','-ac','2','-c:a',bits,out])
def master(source,destination,dur,target=-16.7,lra=11):
 g=f'[0:a]loudnorm=I={target}:LRA={lra}:TP=-1.65:print_format=json'
 def data(log):return json.loads(log[log.rindex('{'):log.rindex('}')+1])
 first=data(call(['-i',source,'-filter_complex',g+'[x]','-map','[x]','-f','null','-']))
 f=g+':measured_I='+first['input_i']+':measured_TP='+first['input_tp']+':measured_LRA='+first['input_lra']+':measured_thresh='+first['input_thresh']+':offset='+first['target_offset']+',aresample=48000,alimiter=limit=.819:level=0:latency=1:attack=4:release=120,apad,atrim=end='+str(dur)
 output=data(make([source],f,destination))
 print(destination,output['output_i'],output['output_tp'],flush=True)
def mp3(f):
 dst=A/(f+'.mp3')
 call(['-i',A/(f+'.wav'),'-c:a','libmp3lame','-q:a','2','-metadata','title='+f.replace('-',' '),'-metadata','artist=Teleion Labs',dst])
 call(['-v','error','-xerror','-i',dst,'-f','null','-'])
def voice(key):
 lens=key=='lens'
 a=W/(key+'-voice0'+('' if lens else '-number')+'.wav');b=W/(key+'-voice1.wav')
 out='One-Disk-Voice' if lens else 'One-Thousandth-Voice'
 ga,gb=(16.8,15.7) if lens else (10.,9.)
 # A tiny sine-like artifact precedes the second sentence of the lens pickup.
 # Mute only the pre-roll and dip at 850 Hz just during the subsequent first phrase.
 bend='volume=0:enable=lt(t\\,2.345),afade=t=in:st=2.34:d=0.066,equalizer=f=850:t=h:w=33:g=-11:enable=lt(t\\,4.5),' if lens else 'afade=t=in:st=0:d=0.12,'
 flt=f'[0:a]highpass=f=65,afade=t=in:st=0:d=0.12,volume={ga}dB,afade=t=out:st=19.66:d=0.3[a];[1:a]highpass=f=65,{bend}volume={gb}dB,afade=t=out:st=19.65:d=0.34[b];[a][b]concat=n=2:v=0:a=1,acompressor=threshold=0.23:ratio=2.0:attack=8:release=125:makeup=1.26,alimiter=limit=.78:attack=4:release=130:latency=1:level=0'
 make([a,b],flt,W/(key+'-voice.wav'))
 master(W/(key+'-voice.wav'),A/(out+'.wav'),40,-18,9);mp3(out)
 return A/(out+'.wav')
def film(key):
 if key=='night':
  # Open the space above the percussion in the tunnel, then bring back the upper spectrum.
  s='[0:a]asplit=2[a][b];[a]volume=1-0.62*max(0\\,min(min((t-24)/2\\,1)\\,(32-t)/0.42)):eval=frame[dry];[b]lowpass=f=1100,volume=0.60*max(0\\,min(min((t-24)/2\\,1)\\,(32-t)/0.42)):eval=frame[low];[1:a]highpass=f=58,lowpass=f=11400,volume=2.1dB,afade=t=out:st=47.49:d=0.5[fx];[dry][low][fx]amix=inputs=3:duration=first:normalize=0,alimiter=limit=.89:latency=1:level=0:attack=4:release=84,afade=t=out:st=47.83:d=0.16'
  make([W/'nightline.wav',W/'night-fx.wav'],s,W/'night-stage.wav')
  master(W/'night-stage.wav',W/'night-master.wav',48,-15.3,10);return
 vo=voice(key)
 sc='orbits' if key=='lens' else 'pinpoints'
 music=A/('Quiet-Orbit.wav' if key=='lens' else 'Pinpoints.wav')
 master(W/(sc+'.wav'),music,40,-17,13);mp3(music.stem)
 fx=P('../cosmos/work/space-fx.wav' if key=='lens' else '../cosmos/work/motion-fx.wav')
 small=('atrim=start=0:end=4.4,asetpts=PTS-STARTPTS,volume=19dB,afade=t=in:st=0:d=0.28,afade=t=out:st=3.09:d=1.3,adelay=20800:all=1' if key=='lens' else 'atrim=start=33:end=44.8,asetpts=PTS-STARTPTS,volume=21dB,afade=t=in:st=0:d=0.7,afade=t=out:st=10:d=1.65,adelay=21300:all=1')
 f=f'[0:a]asplit=2[vo][control];[1:a]volume=-10.6dB[m];[m][control]sidechaincompress=threshold=0.03:ratio=2.8:attack=10:release=380:makeup=1[duck];[2:a]{small}[fx];[vo][duck][fx]amix=inputs=3:duration=first:normalize=0,afade=t=in:st=0:d=0.06,afade=t=out:st=39.54:d=0.45'
 make([vo,music,fx],f,W/(key+'-stage.wav'))
 master(W/(key+'-stage.wav'),W/(key+'-master.wav'),40,-16.2,11)
if __name__=='__main__':
 for k in sys.argv[1:] or ['lens','spots','night']:film(k)

