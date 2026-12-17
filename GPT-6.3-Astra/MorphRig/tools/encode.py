"""Encode a complete frame set. The motion reel uses a clip ID and a take counter."""
from pathlib import Path
import subprocess,sys,json
root=Path(__file__).resolve().parents[1]
def font(name):
    return subprocess.check_output(['fc-match','-f','%{file}',name],text=True)
def encode(shot):
    out=root/'presentation'
    frames=out/'frames'/shot
    sound=[]
    filters=['scale=in_range=full:out_range=tv:out_color_matrix=bt709','format=yuv420p']
    if shot=='face_performance':
        count=412
        sound=['-i',str(root/'source/audio/dialogue.wav'),'-c:a','aac','-b:a','160k','-ar','44100']
    elif shot=='turntable':count=228
    else:
        cues=json.loads((frames/'cue.json').read_text())
        count=sum(c['count'] for c in cues)
        mono=font('DejaVu Sans Mono')
        bold=font('DejaVu Sans:style=Bold')
        filters+=['drawbox=x=42:y=44:w=5:h=56:color=0x40FFE1:t=fill']
        for i,c in enumerate(cues):
            gate=f"enable='between(n,{c['first']},{c['first']+c['count']-1})'"
            title=c['id'].replace('_',' ').upper()
            filters.append(f"drawtext=fontfile={mono}:text='MR  /  {i+1:02d}   +   {c['count']:03d} F':x=62:y=45:fontsize=14:fontcolor=0x66FBE4:{gate}")
            filters.append(f"drawtext=fontfile={bold}:text='{title}':x=60:y=75:fontsize=24:fontcolor=white:{gate}")
    assert all((frames/f'{i:05d}.jpg').exists() for i in range(count))
    subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-threads','3','-framerate','30','-i',str(frames/'%05d.jpg'),*sound,
        '-vf',','.join(filters),'-filter_threads','3','-frames:v',str(count),'-c:v','libx264','-threads','5','-crf','15','-preset','fast',
        '-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709','-movflags','+faststart',str(out/(shot+'.mp4'))],check=True)
if __name__=='__main__':encode(sys.argv[1])
