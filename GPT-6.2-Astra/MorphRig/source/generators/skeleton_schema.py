"""Rest landmarks for the Operative in Blender metres. Left is anatomical left."""
BONES = {}

def bone(name, head, tail, parent=None):
    BONES[name] = dict(head=tuple(head), tail=tuple(tail), parent=parent)

bone("root", (0,0,0), (0,.12,0))
bone("pelvis",(0,0,.94),(0,0,1.06),"root")
bone("spine",(0,0,1.06),(0,0,1.25),"pelvis")
bone("chest",(0,0,1.25),(0,0,1.48),"spine")
bone("neck",(0,0,1.48),(0,0,1.56),"chest")
bone("head",(0,0,1.56),(0,0,1.785),"neck")
bone("jaw",(0,-.018,1.631),(0,-.092,1.579),"head")
for side,sign in (("L",1),("R",-1)):
    suffix = "."+side
    def xyz(x,y,z):
        return (sign*x,y,z)
    def pair(name, a, b, parent):
        bone(name+suffix,xyz(*a),xyz(*b),parent)
    pair("eye",(.034,-.073,1.681),(.034,-.115,1.681),"head")
    pair("clavicle",(.025,0,1.425),(.204,0,1.43),"chest")
    pair("upper_arm",(.204,0,1.43),(.335,-.004,1.175),"clavicle"+suffix)
    pair("forearm",(.335,-.004,1.175),(.442,-.028,.956),"upper_arm"+suffix)
    pair("forearm_twist",(.390,-.016,1.063),(.441,-.028,.957),"forearm"+suffix)
    pair("hand",(.442,-.028,.956),(.483,-.037,.871),"forearm"+suffix)
    pair("thigh",(.105,0,.948),(.109,-.034,.536),"pelvis")
    pair("shin",(.109,-.034,.536),(.112,.013,.098),"thigh"+suffix)
    pair("foot",(.112,.013,.098),(.112,-.120,.05),"shin"+suffix)
    pair("toe",(.112,-.120,.05),(.112,-.205,.044),"foot"+suffix)
    for name,y,z,length in (("index",-.065,.874,.077),("middle",-.044,.869,.086),
                               ("ring",-.024,.874,.078),("pinky",-.005,.883,.060)):
        start=(.483,y,z)
        for i,f in enumerate((.45,.31,.24),1):
            end=(start[0]+length*f*(.35-.11*i),start[1]-.001,start[2]-length*f)
            pair(f"{name}.{i:02}",start,end,("hand" if i==1 else f"{name}.{i-1:02}")+suffix)
            start=end
    points=[(.454,-.054,.926),(.454,-.077,.904),(.455,-.091,.883),(.451,-.095,.865)]
    for i in range(1,4):
        pair(f"thumb.{i:02}",points[i-1],points[i],("hand" if i==1 else f"thumb.{i-1:02}")+suffix)
bone("cable.01",(.115,.098,1.395),(.13,.120,1.298),"chest")
bone("cable.02",(.13,.120,1.298),(.12,.128,1.212),"cable.01")
bone("cell",(-.410,-.048,1.060),(-.428,-.052,1.018),"forearm.R")
bone("beacon",(.157,-.052,1.012),(.157,-.052,1.062),"pelvis")
bone("blade",(-.388,.021,1.081),(-.483,.025,.879),"forearm.R")
SOCKETS={
    "hand_left":("hand.L",(.458,-.047,.851)),
    "hand_right":("hand.R",(-.474,-.046,.892)),
    "emitter_muzzle":("forearm.R",(-.460,-.060,.9489)),
    "blade_base":("blade",(-.414,.038,1.084)),
    "blade_tip":("blade",(-.483,.025,.879)),
    "cell_grip":("cell",(-.419,-.076,1.039)),
    "beacon_anchor":("beacon",(.166,-.052,1.037)),
    "fx_ground":("root",(0,0,.008)),
    "fx_chest":("chest",(0,-.100,1.364)),
}
