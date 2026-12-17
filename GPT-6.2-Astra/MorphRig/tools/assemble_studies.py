from PIL import Image,ImageDraw,ImageFont,ImageOps
import subprocess
from pathlib import Path
root=Path(__file__).resolve().parents[1]
base=root/'.work/motion'
def face(family,px):
    file=subprocess.check_output(['fc-match','-f','%{file}',family],text=True)
    return ImageFont.truetype(file,px)
sans=face('Noto Sans',24);small=face('Noto Sans',18);large=face('Noto Sans:style=Bold',54);mono=face('DejaVu Sans Mono',14)
W,H=1920,1260
im=Image.new('RGB',(W,H),'#e6e7df');d=ImageDraw.Draw(im)
d.rectangle((0,0,W,137),fill='#172f32');d.text((44,23),'MORPHRIG   /   RIG INSPECTION',font=mono,fill='#aedbca')
d.text((40,49),'Deformation studies',font=large,fill='#f3f1e7')
d.text((1490,55),'OPERATIVE   /   LOD 0',font=mono,fill='#dbe2d8')
d.text((1490,80),'EDITABLE BLENDER POSES',font=mono,fill='#9cb6ae')
names=['Overhead reach','Deep squat','Cross-body reach','Axial twist','One knee','Palm support','Closed grip']
descriptions=['Shoulder elevation and underarm volume','Hip compression and planted soles','Organic and prosthetic arm clearance','Spine, clavicle and neck rotation','Rear knee contact and foot support','Loaded palm and wrist alignment','Opposing thumb and power cell']
cw=449;ch=434
for i,(name,detail) in enumerate(zip(names,descriptions)):
    col=i%4;row=i//4
    x=37+465*col;y=164+544*row
    chip=Image.open(base/f'study_{i}.png').convert('RGB')
    im.paste(ImageOps.fit(chip,(cw,ch)),(x,y))
    d.text((x,y+ch+8),name,font=sans,fill='#183331')
    d.text((x,y+ch+42),detail,font=small,fill='#445452')
x=37+465*3;y=164+544
d.rectangle((x,y,x+cw,y+ch),fill='#ced8cf')
d.rectangle((x+23,y+28,x+59,y+32),fill='#ac542f')
d.text((x+22,y+58),'SOURCE',font=mono,fill='#3b5551')
d.text((x+22,y+91),'Operative.blend',font=sans,fill='#16342f')
d.text((x+22,y+184),'ACTION EDITOR',font=mono,fill='#3b5551')
for j,line in enumerate(['Select an action prefixed','“Study •” and inspect frame 1.']):
    d.text((x+22,y+219+j*34),line,font=sans,fill='#16342f')
d.line((38,1220,W-38,1220),fill='#8d9b94',width=1)
d.text((38,1230),'MORPHRIG    /    SOURCE RIG',font=mono,fill='#465952')
d.text((1665,1230),'7 AUTHORED STUDIES',font=mono,fill='#465952')
im.save(root/'docs/rig_studies.jpg',quality=91,subsampling=0)
