"""Paint the complete non-overlapping PBR atlas from chart assignments. Requires numpy and Pillow."""
from pathlib import Path
import json, sys, zlib
import numpy as np
from PIL import Image

def paint(path):
    data=json.loads(path.read_text());sz=data['resolution'];out=path.parent
    C=np.full((sz,sz,3),[52,56,57],np.uint8);N=np.full_like(C,[128,128,255]);O=np.full_like(C,[255,143,0])
    for name,item in data['charts'].items():
        x,y,w,h=item['rect'];_,rgb,rough,metal,kind=data['finishes'][item['finish']]
        pad=4;W=w+pad*2;H=h+pad*2;rng=np.random.default_rng(zlib.crc32(name.encode()))
        u,v=np.meshgrid(np.arange(W)-pad,np.arange(H)-pad)
        noise=rng.normal(0,1,(H,W));dr=rng.normal(0,1,(H,W));base=np.array([int(rgb[k:k+2],16) for k in [0,2,4]])
        fac=np.zeros((H,W));height=noise*.06
        if kind in ('weave','belt','rib'):
            pitch=4 if kind=='weave' else (6 if kind=='belt' else 9)
            a=np.sin((u+np.sin(v*np.pi/pitch)*.7)*np.pi*2/pitch);b=np.sin(v*np.pi*2/(pitch*.72))
            fac=.035*a+.034*b+.026*noise;height=(a*.62+b*.39)*(1 if kind!='rib' else 1.8)+noise*.12
        elif kind in ('skin','leather','grain'):
            fac=.015*noise+.007*np.sin(u*.036)*np.cos(v*.047);height=noise*.21
            if name=='cranium':
                # Fine pigment below the eye line, fading at the bridge and temples.
                xx=(u/(w-1)-.5)*2*np.pi;zz=v/(h-1)
                mask=np.exp(-((abs(xx)-.50)/.28)**2)*np.exp(-((zz-.445)/.08)**2)
                for _ in range(max(4,w//2)):
                    px=rng.integers(2,W-2);py=rng.integers(2,H-2)
                    if rng.random()<mask[py,px]*.92:fac[py-1:py+2,px-1:px+2]-=rng.uniform(.028,.09)*np.array([[0,.2,0],[.3,1,.45],[0,.3,0]])
        elif kind=='hair':
            a=np.sin(u*.51+1.3*np.sin(v*.025)+.65*np.sin(v*.081));b=np.sin(u*1.35+1.7*np.sin(v*.017))
            fac=.055*a+.036*b+.018*noise;height=.50*a+.18*b+noise*.11
        elif kind=='brush':
            a=np.sin(u*.54+.3*np.sin(v*.063));fac=.023*a+.017*noise;height=.24*a+noise*.12
        elif kind=='iris':
            fac=.20*np.sin(u*1.7)+.10*np.sin(u*2.9)+.03*noise;height=fac*.3
        elif kind=='paint':
            fac=.008*noise+.006*np.sin(u*.041)*np.cos(v*.024);height=noise*.13
        else:fac=.007*noise
        pigment=base[None,None,:]*(1+fac[:,:,None])
        if name=='cranium':
            cheek=np.exp(-((abs(xx)-.61)/.30)**2)*np.exp(-((zz-.43)/.085)**2)
            lid=np.exp(-((abs(xx)-.44)/.22)**2)*np.exp(-((zz-.64)/.04)**2)
            pigment+=cheek[:,:,None]*np.array([7,-6,-3])+lid[:,:,None]*np.array([-4,-5,-2])
        color=np.clip(pigment,0,255).astype(np.uint8)
        orm=np.empty_like(color);orm[:,:,0]=255;orm[:,:,1]=np.clip(255*(rough+.017*dr),0,255).astype(np.uint8);orm[:,:,2]=round(255*metal)
        gy,gx=np.gradient(height);nn=np.stack((-gx*.17,-gy*.17,np.ones_like(height)),axis=-1);nn/=np.linalg.norm(nn,axis=2,keepdims=True)
        normal=np.clip(nn*127.5+127.5,0,255).astype(np.uint8)
        for dest,src in [(C,color),(N,normal),(O,orm)]:dest[y-pad:y+h+pad,x-pad:x+w+pad]=src
    for label,img in [('Color',C),('Normal',N),('ORM',O)]:Image.fromarray(np.flipud(img)).save(out/('Atlas_'+label+'.png'),compress_level=4)
if __name__=='__main__':paint(Path(sys.argv[1]))
