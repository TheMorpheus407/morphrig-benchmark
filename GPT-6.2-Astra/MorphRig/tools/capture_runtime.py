"""Assemble the packaged Unreal frame capture and the authored studio motion overview."""
import argparse
from pathlib import Path
import subprocess
from PIL import Image,ImageDraw
from encode_films import ROOT,PAPER,INK,MUTED,ORANGE,text


def slate():
    im=Image.new('RGB',(1280,720),PAPER);d=ImageDraw.Draw(im)
    d.line((42,61,1238,61),fill=INK,width=2)
    text(d,(42,27),'MORPHRIG',22,INK,'display')
    text(d,(42,241),'Packaged showcase',70,INK,'display')
    text(d,(45,358),'Moving aim, interrupted channel and root-motion dash',26,MUTED)
    d.rectangle((44,430,148,435),fill=ORANGE)
    text(d,(44,650),'UNREAL ENGINE 5.8.3   /   LINUX',18,MUTED,'mono')
    return im


def append(studio,folder,out):
    frames=sorted(folder.glob('*.png'))
    if len(frames)!=480:raise ValueError(f'Expected 480 packaged frames, found {len(frames)}')
    out.parent.mkdir(parents=True,exist_ok=True)
    proc=subprocess.Popen(['ffmpeg','-hide_banner','-loglevel','error','-y','-i',str(studio),
        '-f','rawvideo','-pix_fmt','rgb24','-s','1280x720','-r','30','-i','pipe:0',
        '-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[v]','-map','[v]','-c:v','libx264',
        '-preset','fast','-crf','16','-threads','4','-pix_fmt','yuv420p','-movflags','+faststart',str(out)],stdin=subprocess.PIPE)
    buf=slate().tobytes()
    for _ in range(45):proc.stdin.write(buf)
    for path in frames:
        with Image.open(path) as im:
            im=im.convert('RGB')
            if im.size!=(1280,720):im=im.resize((1280,720),Image.Resampling.LANCZOS)
            proc.stdin.write(im.tobytes())
    proc.stdin.close()
    if proc.wait():raise RuntimeError('Encoding the packaged motion overview failed.')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--studio-file',required=True,type=Path)
    p.add_argument('--frames',type=Path,default=ROOT/'.work/runtime_frames')
    p.add_argument('--output',type=Path,default=ROOT/'presentation/motion_showcase.mp4')
    p.add_argument('--record',action='store_true',help='Record the state sequence in the packaged Unreal client first.')
    args=p.parse_args()
    if args.record:
        args.frames.mkdir(parents=True,exist_ok=True)
        subprocess.run([str(ROOT/'tools/run_showcase.sh'),'-RenderOffscreen','-ResX=1280','-ResY=720',
            '-ForceRes','-MorphFilm='+str(args.frames.resolve())],check=True)
    if args.studio_file.resolve()==args.output.resolve():raise ValueError('Use separate studio input and output files.')
    append(args.studio_file,args.frames,args.output)
if __name__=='__main__':main()
