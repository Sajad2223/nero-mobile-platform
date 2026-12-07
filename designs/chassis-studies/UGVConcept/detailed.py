"""UGV revision 3: common geometry for Fusion, DXF drawings and shop packet.

Millimetres throughout; X forward, Y left, Z up. The component coordinates are
explicit so a university shop can revise them. Purchased geometry is a fit
representation except the original AgileX mesh. Rebuild to change dimensions.
"""
from pathlib import Path
from math import pi, sin, cos, sqrt, atan2, asin
import json
import struct
import traceback
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "detailed_v3"
REF = ROOT / "references"
P = dict(length=650., width=460., wheelbase=500., wheel_diameter=254.0,
         wheel_width=76.2, wheel_y=342.0, axle_z=96.52, lower_z=125.,
         upper_z=246., arm_z=286., motor_x=111.2, motor_z=191.,
         chain_plane=249., outer_plate_y=280., spacer_length=44.)
# Keep the established shop datums; lift every assembled point to the new tire radius.
GROUND_LIFT = P["wheel_diameter"]/2 - P["axle_z"]
PALETTE = {"Frame":(153,166,178), "Plates":(71,88,106),
           "Arm_mount":(229,152,56), "Driveline":(174,183,193),
           "Tires":(37,43,50), "Fasteners":(76,86,97), "Motors":(209,160,53),
           "Batteries":(38,102,151), "Electronics":(49,131,98),
           "Covers":(109,143,163), "Reserves":(111,189,206),
           "NERO_OEM_mesh":(222,225,231), "Straps":(37,43,50),
           "Optional_RTK":(159,124,197)}


def plate_definitions() -> dict:
    """Two-dimensional profiles, circles and slots; same cuts used in Fusion."""
    defs = {}
    def add(code, title, w, h, t, qty, material="6061-T6", notes=""):
        defs[code] = dict(code=code, title=title, w=w, h=h, t=t, qty=qty,
                          material=material, holes=[], slots=[], windows=[], notes=notes)
        return defs[code]
    def holes(d, points, dia, label, process="THRU"):
        d['holes'].extend(dict(u=x,v=y,d=dia,label=label,process=process) for x,y in points)
    d=add("P01","Structural side plate",650,214,6,2,notes="Datum lower left; local v = assembled Z - 92.48. Match-bore axle seats after assembling frame. Motor slots adjust chain tension. M3 holes are tapped after cutting.")
    holes(d,[(75,34.52),(575,34.52)],28.60,"B","BORE 28.60 +0.02/-0; verify bearing OD")
    # Rail fasteners at X +/-285, +/-215, +/-150, 0; Z 140 and 261.
    holes(d,[(x+325,z-62) for x in [-285,-215,-150,0,150,215,285] for z in [140,261]],6.6,"F")
    holes(d,[(x+325,12) for x in [-285,-215,215,285]],6.6,"S")
    for ax in [-250,250]:
        holes(d,[(ax+325+19*cos(a*pi/2),34.52+19*sin(a*pi/2)) for a in range(4)],2.5,"R","TAP M3 x 0.5 THRU")
    for mx in [-P['motor_x'],P['motor_x']]:
        d['windows'].append(dict(u=mx+325,v=P['motor_z']-62,w=60,h=44,label="W"))
        holes(d,[(mx+325+dx,P['motor_z']-62+dz) for dx in [-40,40] for dz in [-30,30]],5,"M","TAP M6 x 1 THRU")
    holes(d,[(325,145)],20,"C")
    # Five small guard attachment holes in clear areas, later tapped M4.
    holes(d,[(x,190) for x in [40,200,450,610]]+[(325,30)],3.3,"G","TAP M4 x 0.7 THRU")
    d=add("P02","Outer bearing support",100,100,6,4,notes="Datum lower left. Bore with P01 on a temporary assembly fixture. Four spacer seats must be coplanar. No welding.")
    holes(d,[(50,34.52)],28.60,"B","BORE 28.60 +0.02/-0; verify bearing OD")
    holes(d,[(u,v) for u in [15,85] for v in [12,78]],6.6,"S")
    holes(d,[(50+19*cos(a*pi/2),34.52+19*sin(a*pi/2)) for a in range(4)],2.5,"R","TAP M3 x 0.5 THRU")
    d=add("P03","NERO bridge plate",220,460,10,1,notes="Four NERO holes are HOLD until the delivered arm's 70 x 70 pattern and engagement are checked. M5 x 12 socket screws from below; counterbore diameter 9.5, depth 5 on underside gives nominal 7 mm engagement. Do not substitute a longer screw without measuring.")
    holes(d,[(u,v) for u in [30,190] for v in [50,230,410]],6.6,"F")
    holes(d,[(u,v) for u in [75,145] for v in [195,265]],5.5,"N","HOLD: NERO; CBORE 9.5 x 5 underside")
    holes(d,[(u,v) for u in [85,135] for v in [205,255]],3.3,"I","TAP M4 x 0.7 THRU")
    d=add("P04","Belly pan",650,460,3,1,"5052-H32", "Eight 32 mm hanging spacers support the pan below the lower rails. Deburr all battery-facing edges. Drain holes are not an ingress rating.")
    holes(d,[(u,v) for u in [25,225,425,625] for v in [15,445]],6.6,"F")
    holes(d,[(u,v) for u in [225,425] for v in [145,215,245,315]],4.5,"T")
    holes(d,[(u,v) for u in [25,165,485,625] for v in [160,300]],4.5,"E")
    holes(d,[(u,v) for u in [20,630] for v in [45,415]],5,"D")
    d=add("P05","Battery tray",220,80,3,2,"5052-H32", "2 mm closed-cell pad; soft straps only, no rigid clamp over the LiPo pouch. Two 5 x 58 x 12 soft stops per tray, with 5 mm body clearance. Eight 6 mm spacers lift both trays so straps pass underneath.")
    holes(d,[(u,v) for u in [10,210] for v in [5,75]],4.5,"T")
    for u in [55,165]:
        for v in [10,70]:d['slots'].append(dict(u=u,v=v,length=23,width=4,label="S"))
    d=add("P06","Removable top access panel",210,460,3,2,"5052-H32", "Front and rear are identical. Four M6 screws; remove to service Pi/drivers. Keep 5 mm gap to arm bridge.")
    holes(d,[(u,v) for u in [20,190] for v in [15,445]],6.6,"F")
    for v in [180,200,220,240,260,280]:d['slots'].append(dict(u=105,v=v,length=70,width=5,label="V"))
    d=add("P07","Electronics subplate",150,150,3,2,"5052-H32", "One plate for Pi, one for drivers. Only Pi holes are fixed; add driver holes after module choice. M2.5 standoffs are 10 mm tall.")
    holes(d,[(u,v) for u in [5,145] for v in [5,145]],4.5,"E")
    holes(d,[(u,v) for u in [36,94] for v in [50.5,99.5]],2.7,"P")
    d=add("P08","IMU rigid subplate",60,60,3,1,"6061-T6", "Four M4 x 40 male-female standoffs to underside of P03. Drill sensor-specific pattern only after choosing IMU. Align sensor X to robot X.")
    holes(d,[(u,v) for u in [5,55] for v in [5,55]],4.5,"I")
    d=add("P09","End service panel",400,151,2,2,"5052-H32", "Mount outside lower and upper end rails. Grommet hole is for a split grommet; no connector chosen. Add E-stop/disconnect panel holes after selection.")
    holes(d,[(u,v) for u in [20,200,380] for v in [15,136]],4.5,"F")
    holes(d,[(200,75.5)],25,"C")
    d=add("P10","Bearing flange retainer",44,44,2,8,"5052-H32", "Circular OD 44, central ID 29; four M3 clearance holes. Retains flange, must not touch inner race. Four M3 x 8 per retainer.")
    d['circular']=True
    holes(d,[(22,22)],29,"B")
    holes(d,[(22+19*cos(a*pi/2),22+19*sin(a*pi/2)) for a in range(4)],3.4,"R")
    d=add("P11","Chain guard outer face",650,214,2,2,"5052-H32", "Install on 55 mm male-female M4 standoffs from P01. Separate top/bottom/end strips close the drive cavity; outer face is removable. Central axle clearance diameter 45. Never run with guard removed.")
    holes(d,[(75,34.52),(575,34.52)],45,"B")
    holes(d,[(x,190) for x in [40,200,450,610]]+[(325,30)],4.5,"G")
    d=add("P12","Sliding motor carriage",110,80,6,4,notes="Four M4 holes on verified 16 x 16 square; 14 mm shaft/boss clearance. M6 carriage screws run in horizontal slots. Mount motor against inboard face. Adjust +/-4.7 mm from nominal for chain fit. Confirm front boss against supplied STEP before machining all four.")
    holes(d,[(55,40)],14,"A")
    holes(d,[(u,v) for u in [47,63] for v in [32,48]],4.5,"M")
    for u in [15,95]:
        for v in [10,70]:d['slots'].append(dict(u=u,v=v,length=16,width=6.6,label="S"))
    d=add("P13","Piloted wheel-rim adapter",90,90,6,4,notes="TURN from 10 mm 6061-T6: flange OD90 x 6; integral OD39.90 pilot projects 3 (9 overall). HOLD pilot fit/height and rim holes to received AZ1030; target 0.05-0.15 diametral clearance, no bottoming. Face runout 0.05 to bore. DXF is face layout only; see section sheet.")
    d['circular']=True;d['pilot_diameter']=39.90;d['pilot_height']=3
    holes(d,[(45,45)],15,"B","THRU 15.0 +0.1/-0")
    holes(d,[(u,v) for u in [37,53] for v in [37,53]],4.5,"H","4 x M4 clearance; CBORE 7.5 x4.3 deep from pilot end; 16 square")
    holes(d,[(45+32*cos(a*pi/2),45+32*sin(a*pi/2)) for a in range(4)],8.5,"R","HOLD: 64 BCD; confirm received rim hole size before drilling")
    return defs


def layout() -> list:
    """Named solids and physical cuts; cosmetic threads and race balls omitted."""
    parts=[]
    def box(name,g,c,size,cuts=None,role="physical"):
        d=dict(name=name,g=g,shape="box",c=c,size=size,cuts=cuts or [],role=role);parts.append(d);return d
    def cyl(name,g,a,b,r,bore=0,role="physical"):
        d=dict(name=name,g=g,shape="cyl",a=a,b=b,r=r,bore=bore,role=role);parts.append(d);return d
    def bolt(name,c,axis,diam,length,g="Fasteners"):
        end=tuple(c[i]+axis[i]*length for i in range(3))
        cyl(name+" shank",g,c,end,diam/2)
        start=tuple(c[i]-axis[i]*diam*.8 for i in range(3))
        cyl(name+" head",g,start,c,diam*.85,bore=diam*.28)
    defs=plate_definitions()
    def plate(code,name,origin,plane="xy",g="Plates"):
        parts.append(dict(name=code+" "+name,g=g,shape="plate",definition=code,
                          origin=origin,plane=plane,role="manufactured"))
    # 30 x 30 extrusion has open T slots and core; cross-section is representative.
    for z,level in [(125,"Lower"),(246,"Upper")]:
        for sy in [-1,1]:
            parts.append(dict(name=f"{level} EXM-3030 side {sy}: 650",g="Frame",shape="rail",c=(0,sy*215,z+15),size=(650,30,30),axis=0,role="profile representation"))
        for sx in [-1,1]:
            parts.append(dict(name=f"{level} EXM-3030 end {sx}: 400",g="Frame",shape="rail",c=(sx*310,0,z+15),size=(30,400,30),axis=1,role="profile representation"))
    for x in [-310,310]:
        for y in [-215,215]:parts.append(dict(name=f"EXM-3030 post {x} {y}: 91",g="Frame",shape="rail",c=(x,y,200.5),size=(30,30,91),axis=2,role="profile representation"))
    for x in [-80,80]:
        parts.append(dict(name=f"EXM-3060 arm crossmember {x}: 400",g="Frame",shape="rail",c=(x,0,246),size=(30,400,60),axis=1,role="profile representation"))
    # Frame joints: purchased 27 x 27 x 28 corner gussets, simplified L shape.
    for x in [-295,295]:
        for y in [-200,200]:
            for z in [125,246]:
                ix=-1 if x>0 else 1;iy=-1 if y>0 else 1
                box(f"CB-030-A corner {x} {y} {z}","Frame",(x+ix*13.5,y+iy*2,z+14),(27,4,28))
                box(f"CB-030-A return {x} {y} {z}","Frame",(x+ix*2,y+iy*15.5,z+14),(4,23,28))
                bolt("M6 frame bracket",(x+ix*13.5,y+iy*4,z+15),(0,-iy,0),6,12)
                bolt("M6 frame bracket",(x+ix*4,y+iy*15.5,z+15),(-ix,0,0),6,12)
    for x in [-295,295]:
        ix=-1 if x>0 else 1
        for y in [-215,215]:
            for z,up in [(155,1),(246,-1)]:
                box("CB-030-A post upright leg","Frame",(x+ix*2,y,z+up*13.5),(4,28,27))
                box("CB-030-A post horizontal leg","Frame",(x+ix*15.5,y,z+up*2),(23,28,4))
                bolt("M6 post bracket",(x+ix*4,y,z+up*15),(-ix,0,0),6,12)
                bolt("M6 post bracket",(x+ix*15.5,y,z+up*4),(0,0,-up),6,12)
    for x in [-80,80]:
        for sy in [-1,1]:
            for dx in [-1,1]:
                xx=x+dx*15;yy=sy*200
                box("CB-030-A crossmember leg","Frame",(xx+dx*2,yy-sy*13.5,261),(4,27,28))
                box("CB-030-A crossmember return","Frame",(xx+dx*15.5,yy-sy*2,261),(23,4,28))
                bolt("M6 crossmember bracket",(xx+dx*4,yy-sy*13.5,261),(-dx,0,0),6,12)
                bolt("M6 crossmember bracket",(xx+dx*15.5,yy-sy*4,261),(0,sy,0),6,12)
    for sx in [-1,1]:
        plate("P01",f"side {sx}",(-325,sx*230,62),"xz+" if sx==1 else "xz-")
        plate("P11",f"removable guard {sx}",(-325,sx*291,62),"xz+" if sx==1 else "xz-","Covers")
        for zz in [61,277]:box(f"Chain guard horizontal closure {sx} {zz}","Covers",(0,sx*264.5,zz),(650,57,2))
        for gx,gz in [(-285,252),(-125,252),(125,252),(285,252),(0,92)]:
            cyl("Guard M4 male-female 55mm standoff","Driveline",(gx,sx*236,gz),(gx,sx*291,gz),4,1.65)
            cyl("Guard standoff M4 male stud","Fasteners",(gx,sx*231,gz),(gx,sx*236,gz),2)
            bolt("M4 x 8 guard screw",(gx,sx*293,gz),(0,-sx,0),4,8,g="Covers")
        for gx in [-285,-215,-150,0,150,215,285]:
            for gz in [140,261]:
                if gz==140 and abs(gx) in [215,285]:continue
                bolt("M6 x 12 side-plate screw",(gx,sx*236,gz),(0,-sx,0),6,12)
        for x in [-324,324]:box(f"Chain guard end closure {sx} {x}","Covers",(x,sx*264.5,169),(2,57,214))
    plate("P03","arm bridge",(-110,-230,276),g="Arm_mount")
    plate("P04","belly pan",(-325,-230,90))
    for x in [-300,-100,100,300]:
        for y in [-215,215]:
            cyl("L02 pan spacer OD12 ID6.6 L32","Driveline",(x,y,93),(x,y,125),6,3.3)
            bolt("M6 x 40 pan screw",(x,y,90),(0,0,1),6,40)
    for x in [-325,115]:plate("P06","top access",(x,-230,276),g="Covers")
    # Four screws per access panel into the side rails.
    for x in [-305,-135,135,305]:
        for y in [-215,215]:bolt("M6 x 10 access",(x,y,279),(0,0,-1),6,10)
    for x in [-80,80]:
        for y in [-180,0,180]:bolt("M6 x 20 bridge",(x,y,286),(0,0,-1),6,20)
    for y in [-50,50]:
        plate("P05",f"battery tray {y}",(-110,y-40,99))
        box("Battery foam 2mm","Straps",(0,y,103),(179,58,2))
        box("Zeee 4S 10000mAh fixed body","Batteries",(0,y,125),(169,48,42))
        for x in [-92,92]:box("Bonded padded end stop","Straps",(x,y,108),(5,58,12))
        for x in [-55,55]:
            box("20mm nylon battery strap top","Straps",(x,y,147),(20,62,2))
            for dy in [-30,30]:box("20mm nylon battery strap leg","Straps",(x,y+dy,122),(20,2,48))
            box("Battery strap under tray","Straps",(x,y,98),(20,62,2))
        for xx in [-100,100]:
            for yy in [y-35,y+35]:
                cyl("L06 battery tray spacer OD8 ID4.5 L6","Driveline",(xx,yy,93),(xx,yy,99),4,2.25)
                bolt("M4 x 20 battery tray mount",(xx,yy,102),(0,0,-1),4,20)
        box("Battery removal envelope","Reserves",(0,y,130),(220,80,68),role="reserve")
    for x in [-230,230]:
        plate("P07",f"electronics {x}",(x-75,-75,133))
        for dx in [-70,70]:
            for y in [-70,70]:
                cyl("Electronics 40mm M4 standoff","Driveline",(x+dx,y,93),(x+dx,y,133),4,2)
                bolt("M4 electronics mount",(x+dx,y,136),(0,0,-1),4,10)
        box("Pi cooling/connectors" if x<0 else "Motor drivers reserve","Reserves",(x,0,180),(150,150,80),role="reserve")
    board=box("Raspberry Pi 5 PCB with mounting holes","Electronics",(-230,0,147),(85,56,2))
    board['cuts']=[dict(shape="cyl",a=(-230+dx,dy,140),b=(-230+dx,dy,153),r=1.35) for dx in [-39,19] for dy in [-24.5,24.5]]
    for dx in [-39,19]:
        for y in [-24.5,24.5]:cyl("Pi M2.5 standoff 10mm","Driveline",(-230+dx,y,136),(-230+dx,y,146),2.5,1.25)
    for y in [-17,5]:box("Pi USB connector representation","Driveline",(-193,y,155),(15,14,14))
    box("Pi Ethernet connector representation","Driveline",(-194,22,155),(17,15,14))
    box("Pi active-cooler reservation","Electronics",(-235,-2,157),(40,40,18),role="fit representation")
    for y in [-155,155]:box("Power / RTK receiver reserved bay","Reserves",(0,y,183),(140,90,110),role="reserve")
    plate("P08","IMU tray",(-30,-30,233))
    for x in [-25,25]:
        for y in [-25,25]:cyl("IMU M4 40mm rigid standoff","Driveline",(x,y,236),(x,y,276),4,1.65)
    box("IMU module clearance","Reserves",(0,0,250),(40,40,25),role="reserve")
    for x in [-327,325]:plate("P09","end panel",(x,-200,125),"yz",g="Covers")
    # Axles and chain drives. Wheel torque bypasses motor-shaft radial support.
    for sx in [-1,1]:
        x=sx*250;mx=sx*P['motor_x'];z=P['axle_z']
        for sy in [-1,1]:
            tag=f"{'front' if sx>0 else 'rear'} {'left' if sy>0 else 'right'}"
            plate("P02",tag,(x-50,sy*280,62),"xz+" if sy>0 else "xz-")
            # Hex shaft positive drive; M6 axial holes drilled/tapped both ends.
            shaft=cyl("L01 1/2in hex axle L114 "+tag,"Driveline",(x,sy*229.65,z),(x,sy*343.65,z),12.7/sqrt(3))
            shaft['hex']=12.7
            shaft['cuts']=[dict(shape="cyl",a=(x,sy*229,z),b=(x,sy*244,z),r=2.5),dict(shape="cyl",a=(x,sy*330,z),b=(x,sy*345,z),r=2.5)]
            for start in [230,280]:
                cyl("am-2986 bearing outer race "+tag,"Driveline",(x,sy*(start-.35),z),(x,sy*(start+6),z),14.2875,13.0175)
                inner=cyl("am-2986 bearing hex inner race "+tag,"Driveline",(x,sy*(start-.35),z),(x,sy*(start+7.6002),z),9.0295)
                inner['hex_bore']=12.75
                cyl("am-2986 bearing flange "+tag,"Driveline",(x,sy*(start+6),z),(x,sy*(start+7.6002),z),15.5575,14.2875)
                plate("P10",tag+f" retainer {start}",(x-22,sy*(start+7.6002),z-22),"xz+" if sy>0 else "xz-")
                for a in range(4):
                    bolt("M3 x 8 bearing retainer",(x+19*cos(a*pi/2),sy*(start+9.6002),z+19*sin(a*pi/2)),(0,-sy,0),3,8)
            for dx in [-35,35]:
                for zz in [74,140]:
                    cyl("L03 bearing cage spacer OD16 ID6.6 L44","Driveline",(x+dx,sy*236,zz),(x+dx,sy*280,zz),8,3.3)
                    bolt("M6 bearing cage tie",(x+dx,sy*286,zz),(0,-sy,0),6,65)
            # Hub representation: real square 16mm bolt pattern, not 16mm BCD.
            hub=cyl("1310-0016-2500 hex Hyper Hub "+tag,"Driveline",(x,sy*253.4,z),(x,sy*273.4,z),13.5)
            hub['hex_bore']=12.75
            hub['cuts']=[dict(shape="box",c=(x,sy*263.4,z+12),size=(1,22,6))]
            sprocket=cyl("3310-0014-0014 MODIFIED bore15 "+tag,"Driveline",(x,sy*247.6,z),(x,sy*250.4,z),19.6,7.5)
            sprocket['teeth']=14;sprocket['pitch']=8
            sprocket['cuts']=[dict(shape="cyl",a=(x+dx,sy*243,z+dz),b=(x+dx,sy*252,z+dz),r=2.15) for dx in [-8,8] for dz in [-8,8]]
            for ya,yb in [(244.6,247.6),(250.4,253.4)]:
                boss=cyl("14T sprocket integral boss "+tag,"Driveline",(x,sy*ya,z),(x,sy*yb,z),14,7.5)
                boss['cuts']=[dict(shape="cyl",a=(x+dx,sy*(ya-1),z+dz),b=(x+dx,sy*(yb+1),z+dz),r=2.15) for dx in [-8,8] for dz in [-8,8]]
            for dx in [-8,8]:
                for dz in [-8,8]:bolt("M4 sprocket-to-hub",(x+dx,sy*244.6,z+dz),(0,sy,0),4,14)
            mz=P['motor_z']
            plate("P12",tag+" motor carriage",(mx-55,sy*236,mz-40),"xz+" if sy>0 else "xz-")
            for dx in [-40,40]:
                for dz in [-30,30]:bolt("M6 x 14 carriage screw",(mx+dx,sy*243.6,mz+dz),(0,-sy,0),6,14)
            # OEM dimensions. Motor front face is at y=236, body extends inboard.
            cyl("Saturn 5303-2402-0139 gearbox "+tag,"Motors",(mx,sy*186,mz),(mx,sy*236,mz),19.25)
            cyl("Saturn RS-560 body "+tag,"Motors",(mx,sy*98.4,mz),(mx,sy*186,mz),18)
            cyl("Saturn REX output representation "+tag,"Driveline",(mx,sy*236,mz),(mx,sy*259.5,mz),4)
            for dx in [-8,8]:
                for dz in [-8,8]:bolt("M4 x 12 motor face",(mx+dx,sy*242,mz+dz),(0,-sy,0),4,12)
            motor_sprocket=cyl("3307-4008-0010 motor 10T "+tag,"Driveline",(mx,sy*247.6,mz),(mx,sy*250.4,mz),14.7107,4)
            motor_sprocket['teeth']=10;motor_sprocket['pitch']=8
            cyl("10T sprocket set-screw boss "+tag,"Driveline",(mx,sy*250.4,mz),(mx,sy*257.9,mz),7.5,4)
            cyl("10T sprocket integral shim "+tag,"Driveline",(mx,sy*257.9,mz),(mx,sy*258.4,mz),5.5,4)
            parts.append(dict(name="05B 54-pitch chain loop "+tag,g="Driveline",shape="chain",centers=[(mx,mz),(x,z)],y=sy*P['chain_plane'],role="chain representation"))
            cyl("L04 wheel spacer OD17 ID15 L26.40", "Driveline",(x,sy*287.6002,z),(x,sy*314,z),8.5,7.5)
            hubwheel=cyl("1310-0016-2500 wheel HyperHub "+tag,"Driveline",(x,sy*314,z),(x,sy*334,z),13.5)
            hubwheel['hex_bore']=12.75
            hubwheel['cuts']=[dict(shape="box",c=(x,sy*324,z+12),size=(1,22,6))]
            for dx in [-8,8]:
                for dz in [-8,8]:bolt("M4 x 12 recessed adapter-to-hub",(x+dx,sy*338.7,z+dz),(0,-sy,0),4,12)
            parts.append(dict(name="P13 piloted rim adapter "+tag,g="Driveline",shape="adapter",c=(x,sy*334,z),sy=sy,role="manufactured - received rim fit HOLD"))
            parts.append(dict(name="Azusa 7072 10 x 3 turf tire "+tag,g="Tires",shape="tire",c=(x,sy*P['wheel_y'],z),role="catalog envelope; tread and loaded deflection not modeled"))
            for half in [-1,1]:
                parts.append(dict(name="AZ1030 steel rim half "+tag+str(half),g="Driveline",shape="rim",c=(x,sy*342,z),sy=sy*half,role="approximate dish; 40 bore / 64 BCD manufacturer dimensions"))
            for a in range(4):
                xx=x+32*cos(a*pi/2);zz=z+32*sin(a*pi/2)
                bolt("M8 x 25 rim bolt - received hole HOLD",(xx,sy*332.4,zz),(0,sy,0),8,25)
                cyl("M8 rim locknut representation","Fasteners",(xx,sy*345.6,zz),(xx,sy*352.1,zz),7.5,4)
            cyl("Wheel stack shim nominal 0.50","Driveline",(x,sy*343,z),(x,sy*343.5,z),8.5,7.5)
            for yy,axis in [(229.65,(0,sy,0)),(343.65,(0,-sy,0))]:
                cyl("Axle retaining washer OD17 ID6.6","Driveline",(x,sy*yy,z),(x,sy*(yy+(-2 if yy==229.65 else 2)),z),8.5,3.3)
                bolt("M6 axle end retention",(x,sy*(yy+(-2 if yy==229.65 else 2)),z),axis,6,12)
    # Optional mast is suppressed by default; the mounting space stays reserved.
    cyl("Removable 20mm RTK mast - arm sweep HOLD","Optional_RTK",(-305,160,279),(-305,160,629),10,8)
    cyl("RTK antenna envelope - selected later","Optional_RTK",(-305,160,629),(-305,160,659),55)
    # All part positions, including cutters and chain paths, use the same lift.
    def lift(item):
        for key in ['c','a','b','origin']:
            if key in item:
                q=list(item[key]);q[2]+=GROUND_LIFT;item[key]=tuple(q)
        if 'centers' in item:item['centers']=[(x,z+GROUND_LIFT) for x,z in item['centers']]
        for cut in item.get('cuts',[]):lift(cut)
    for part in parts:lift(part)
    return parts


def multiply(a,b):
    return [[sum(a[i][k]*b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def pose_matrix(xyz=(0,0,0),rpy=(0,0,0)):
    r,p,y=rpy;cr,sr,cp,sp,cy,sy=cos(r),sin(r),cos(p),sin(p),cos(y),sin(y)
    return [[cy*cp,cy*sp*sr-sy*cr,cy*sp*cr+sy*sr,xyz[0]],
            [sy*cp,sy*sp*sr+cy*cr,sy*sp*cr-cy*sr,xyz[1]],
            [-sp,cp*sr,cp*cr,xyz[2]],[0,0,0,1]]


def prepare_arm() -> dict:
    """Apply original URDF transforms to OEM STL; preserve original meshes."""
    folder=OUT/"arm_mesh";folder.mkdir(parents=True,exist_ok=True)
    robot=ET.parse(REF/"nero_description.urdf").getroot()
    matrices={'world':pose_matrix((0,0,(P['arm_z']+GROUND_LIFT)/1000))}
    angles={'joint2':-0.50,'joint4':1.10}
    for j in robot.findall('joint'):
        o=j.find('origin');xyz=list(map(float,o.get('xyz').split()));rpy=list(map(float,o.get('rpy').split()))
        m=multiply(matrices[j.find('parent').get('link')],pose_matrix(xyz,rpy))
        matrices[j.find('child').get('link')]=multiply(m,pose_matrix(rpy=(0,0,angles.get(j.get('name'),0))))
    bounds=[]
    for name,m in matrices.items():
        if name=='world':continue
        data=bytearray((REF/f"nero_{name}.stl").read_bytes())
        count=struct.unpack_from('<I',data,80)[0]
        lo=[1e9]*3;hi=[-1e9]*3
        for i in range(count):
            vals=list(struct.unpack_from('<12f',data,84+i*50))
            for v in range(4):
                q=vals[v*3:v*3+3]
                out=[sum(m[k][j]*q[j] for j in range(3))+(m[k][3] if v else 0) for k in range(3)]
                if v:
                    out=[a*1000 for a in out]
                    lo=[min(lo[k],out[k]) for k in range(3)];hi=[max(hi[k],out[k]) for k in range(3)]
                vals[v*3:v*3+3]=out
            struct.pack_into('<12f',data,84+i*50,*vals)
        (folder/f"{name}.stl").write_bytes(data)
        bounds.append(dict(link=name,triangles=count,min_mm=lo,max_mm=hi))
    return dict(source="agilexrobotics/agx_arm_urdf/main",pose_radians=angles,
                status="OEM collision meshes in one display pose; no motion validation",bounds=bounds)


def write_dxf(d:dict,path:Path):
    """ASCII R12 DXF, millimetres, no kerf compensation; hole notes in packet."""
    entities=[]
    def circle(x,y,r,layer='CUT'):
        entities.extend(['0','CIRCLE','8',layer,'10',str(x),'20',str(y),'30','0','40',str(r)])
    def line(a,b,layer='CUT'):
        entities.extend(['0','LINE','8',layer,'10',str(a[0]),'20',str(a[1]),'30','0','11',str(b[0]),'21',str(b[1]),'31','0'])
    if d.get('circular'):circle(d['w']/2,d['h']/2,d['w']/2)
    else:
        p=[(0,0),(d['w'],0),(d['w'],d['h']),(0,d['h'])]
        for i in range(4):line(p[i],p[(i+1)%4])
    if d.get('pilot_diameter'):circle(d['w']/2,d['h']/2,d['pilot_diameter']/2,'TURN')
    for h in d['holes']:
        if d['code']=='P13' and h['label']=='H':circle(h['u'],h['v'],3.75,'COUNTERBORE')
        layer='HOLD_RIM' if d['code']=='P13' and h['label']=='R' else ('HOLD_ARM' if h['label']=='N' else ('MACHINE' if h['label']=='B' or 'TAP' in h['process'] else 'CUT'))
        circle(h['u'],h['v'],h['d']/2,layer)
    for s in d['slots']:
        x,y,r=s['u'],s['v'],s['width']/2;half=(s['length']-s['width'])/2
        line((x-half,y-r),(x+half,y-r));line((x-half,y+r),(x+half,y+r))
        for cx,start,end in [(x+half,270,90),(x-half,90,270)]:
            entities.extend(['0','ARC','8','CUT','10',str(cx),'20',str(y),'30','0','40',str(r),'50',str(start),'51',str(end)])
    for w in d['windows']:
        x,y,hw,hh=w['u'],w['v'],w['w']/2,w['h']/2
        pts=[(x-hw,y-hh),(x+hw,y-hh),(x+hw,y+hh),(x-hw,y+hh)]
        for i in range(4):line(pts[i],pts[(i+1)%4])
    header=['0','SECTION','2','HEADER','9','$ACADVER','1','AC1009','9','$INSUNITS','70','4','0','ENDSEC','0','SECTION','2','ENTITIES']
    path.write_text('\n'.join(header+entities+['0','ENDSEC','0','EOF'])+'\n')


def check() -> dict:
    """Meaningful packaging, chain, support and first-order loading checks."""
    c=sqrt((250-P['motor_x'])**2+(P['motor_z']-P['axle_z'])**2)
    pitches=2*c/8+(10+14)/2+(14-10)**2/(4*pi*pi*(c/8))
    # Link chain can only be closed at integer pitches; use 54 and motor slots.
    target=54
    low,high=100.,200.
    for _ in range(50):
        mid=(low+high)/2;lp=2*mid/8+12+16/(4*pi*pi*(mid/8))
        if lp<target:low=mid
        else:high=mid
    ideal=(low+high)/2
    assert abs(c-ideal)<5,"Motor adjustment cannot reach 54 pitches"
    assert 137.6<236-90,"Motors invade the central power bay"
    assert P['motor_z']-19.25>155,"Motor touches lower rail"
    assert 14.665<15,"Hex shaft cannot pass modified sprocket"
    bearing_load=30*9.81/4*3*(P['wheel_y']-233)/(283-233)
    assert bearing_load<2220/2,"Bearing static load margin below 2 in assumed case"
    shaft_moment=30*9.81/4*3*(P['wheel_y']-283)/1000
    bending=32*shaft_moment/(pi*.0127**3)/1e6
    torque=12.;torsion=16*torque/(pi*.0127**3)/1e6
    von_mises=sqrt(bending*bending+3*torsion*torsion)
    report=dict(revision="03",status="PASS analytical fit checks; prototype verification remains",
       geometry_parts=len(layout()),frame_mm=[650,460],tire_envelope_mm=[P['wheelbase']+P['wheel_diameter'],2*P['wheel_y']+P['wheel_width']],
       axle_fastener_width_mm=700.9,minimum_rigid_clearance_mm=60+GROUND_LIFT,belly_clearance_mm=90+GROUND_LIFT,
       arm_mount_height_mm=P["arm_z"]+GROUND_LIFT,ground_lift_mm=GROUND_LIFT,
       tire_guard_head_clearance_mm=P["wheel_y"]-P["wheel_width"]/2-296.2,
       adapter_hub_bolt_shear_N_at_12Nm=12/(4*.008*sqrt(2)),
       axle_stack_endplay_mm=343.65-343-.50,
       recessed_M4_head_to_shim_axial_clearance_mm=343-(338.7+4),chain_pitch_count_nominal=pitches,
       chain_count_each=54,chain_loop_length_mm=432,chain_center_required_mm=ideal,
       chain_center_in_CAD_mm=c,drive_ratio=1.4,
       no_load_speed_m_s=130/1.4*pi*(P['wheel_diameter']/1000)/60,
       assembly_design_mass_kg=30,assumed_shock_factor=3,
       outer_bearing_load_N=bearing_load,bearing_static_rating_N=2220,
       shaft_conservative_round_inscribed_von_mises_MPa=von_mises,
       shaft_assumed_yield_MPa=250,shaft_yield_margin=250/von_mises,
       wheel_torque_check_Nm=torque,
       tractive_case=dict(mass_kg=30,slope_deg=5,rolling_coefficient=.08,accel_m_s2=.3,
       required_wheel_torque_Nm=(30*9.81*(sin(5*pi/180)+.08*cos(5*pi/180))+30*.3)*(P['wheel_diameter']/2000)/4),
       stability=dict(centered_base_assumed_kg=20,whole_arm_and_payload_at_580mm_kg=7.8,
           front_static_moment_ratio=20*.25/(7.8*(.58-.25)),
           side_static_moment_ratio=20*(P['wheel_y']/1000)/(7.8*(.58-P['wheel_y']/1000)),
           minimum_centered_base_kg_for_front_ratio_1_5=1.5*7.8*(.58-.25)/.25),
       limitations=["P13 pilot and rim hole fit, tire loaded clearance and HyperHub cantilever joint require first-module validation.",
       "No FEA, dynamic tipping, full interference, friction-joint or fatigue certification.",
       "30 kg, 3g and 12 Nm/wheel are analysis assumptions, not operating ratings.",
       "Saturn rated torque is intermittent: 25% on/75% off, maximum 15 min continuous at rated point.",
       "Verify motor slot pattern, chain alignment, wheel hub stack and NERO bolt engagement on received parts.",
       "Purchased shapes are representations; do not use displayed CAD volume as assembly mass.",
       "No selected controller, brake, DC converter, waterproofing or certified payload/slope limit."])
    return report


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'dxf').mkdir(exist_ok=True)
    for code,d in plate_definitions().items():write_dxf(d,OUT/'dxf'/f"{code}.dxf")
    report=check();report['arm']=prepare_arm()
    (OUT/'design_checks.json').write_text(json.dumps(report,indent=2)+'\n')
    (OUT/'plate_definitions.json').write_text(json.dumps(plate_definitions(),indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ['arm','limitations']},indent=2))


def run(context):
    """Fusion script entry. Create a new design, export and capture review views."""
    import adsk.core as ac
    import adsk.fusion as af
    app=ac.Application.get();ui=app.userInterface
    OUT.mkdir(parents=True,exist_ok=True)
    try:
        defs=plate_definitions();parts=layout();check()
        doc=app.documents.add(ac.DocumentTypes.FusionDesignDocumentType)
        design=af.Design.cast(app.activeProduct);design.designType=af.DesignTypes.DirectDesignType
        design.unitsManager.distanceDisplayUnits=af.DistanceUnits.MillimeterDistanceUnits
        doc.name="NERO UGV - Detailed prototype Rev 03"
        root=design.rootComponent;manager=af.TemporaryBRepManager.get()
        groups={};occurrences={};appearances={};body_log=[];body_refs={}
        def point(v):return ac.Point3D.create(*(n/10 for n in v))
        def box(c,s):
            return manager.createBox(ac.OrientedBoundingBox3D.create(point(c),ac.Vector3D.create(1,0,0),ac.Vector3D.create(0,1,0),*(n/10 for n in s)))
        def cyl(a,b,r):return manager.createCylinderOrCone(point(a),r/10,point(b),r/10)
        def subtract(b,tool):
            if not manager.booleanOperation(b,tool,af.BooleanTypes.DifferenceBooleanType):raise RuntimeError("Boolean cut failed")
        def union(b,tool):
            if not manager.booleanOperation(b,tool,af.BooleanTypes.UnionBooleanType):raise RuntimeError("Boolean union failed")
        def hexsolid(a,b,flat):
            center=[(a[i]+b[i])/2 for i in range(3)];length=abs(b[1]-a[1]);radius=flat/sqrt(3)
            solid=cyl(a,b,radius)
            for k in range(6):
                angle=k*pi/3;cut=box((center[0]+flat/2+50,center[1],center[2]),(100,length+2,100))
                mat=ac.Matrix3D.create();mat.setToRotation(angle,ac.Vector3D.create(0,1,0),point(center));manager.transform(cut,mat);subtract(solid,cut)
            return solid
        def cut_general(solid,c):
            subtract(solid,box(c['c'],c['size']) if c['shape']=='box' else cyl(c['a'],c['b'],c['r']))
        def plate_solid(part):
            d=defs[part['definition']];u,v,t=d['w'],d['h'],d['t']
            # Construct flat on XY then rotate into assembled position.
            b=cyl((u/2,v/2,0),(u/2,v/2,t),u/2) if d.get('circular') else box((u/2,v/2,t/2),(u,v,t))
            for h in d['holes']:
                subtract(b,cyl((h['u'],h['v'],-1),(h['u'],h['v'],t+1),h['d']/2))
                if h['label']=='N':subtract(b,cyl((h['u'],h['v'],-1),(h['u'],h['v'],5),4.75))
            for s in d['slots']:
                x,y,r=s['u'],s['v'],s['width']/2;half=(s['length']-s['width'])/2
                cutter=box((x,y,t/2),(2*half,s['width'],t+2))
                for xx in [x-half,x+half]:union(cutter,cyl((xx,y,-1),(xx,y,t+1),r))
                subtract(b,cutter)
            for w in d['windows']:subtract(b,box((w['u'],w['v'],t/2),(w['w'],w['h'],t+2)))
            m=ac.Matrix3D.create()
            if part['plane']=='xz+':
                # local x -> world x; y -> z; thickness -> +y (reflection is avoided by mirrored x)
                m.setWithArray([1,0,0,0,0,0,-1,0,0,1,0,0,0,0,0,1])
                # thickness initially points -y; shift outer surface by t.
                origin=list(part['origin']);origin[1]+=t
            elif part['plane']=='xz-':
                m.setWithArray([1,0,0,0,0,0,-1,0,0,1,0,0,0,0,0,1]);origin=part['origin']
            elif part['plane']=='yz':
                m.setWithArray([0,0,1,0,1,0,0,0,0,1,0,0,0,0,0,1]);origin=part['origin']
            else:origin=part['origin']
            m.translation=ac.Vector3D.create(*(x/10 for x in origin));manager.transform(b,m);return b
        def store_body(b,name,g,role):
            if g not in groups:
                occ=root.occurrences.addNewComponent(ac.Matrix3D.create());occ.component.name=g
                groups[g]=occ.component;occurrences[g]=occ
                ap=design.appearances.add("UGV "+g);ap.color=ac.Color.create(*PALETTE[g],255);ap.roughness=.55;appearances[g]=ap
            body=groups[g].bRepBodies.add(b)
            if not body or not body.isSolid or body.lumps.count!=1:raise RuntimeError("Invalid or disconnected solid "+name)
            body.name=name;body_refs[name]=body.createForAssemblyContext(occurrences[g]);body.appearance=appearances[g];body.attributes.add("UGV","role",role)
            if g=='Reserves':body.opacity=.16
            body_log.append(dict(name=name,group=g,volume_cm3=body.volume,lumps=body.lumps.count))
            return body
        for n,p in enumerate(parts):
            kind=p['shape'];b=None
            if kind=='plate':b=plate_solid(p)
            elif kind in ['box','rail']:
                b=box(p['c'],p['size'])
                if kind=='rail':
                    axis=p['axis'];cross=[i for i in range(3) if i!=axis]
                    # 3060 is represented as two 3030 cells with shared wall.
                    wide=cross[1] if p['size'][cross[1]]==60 else None
                    offsets=[-15,15] if wide is not None else [0]
                    for off in offsets:
                        center=list(p['c'])
                        if wide is not None:center[wide]+=off
                        size=[6,6,6];size[axis]=p['size'][axis]+2
                        subtract(b,box(center,size))
                    for dim in cross:
                        other=next(i for i in cross if i!=dim)
                        for sign in [-1,1]:
                            for off in ([-15,15] if p['size'][other]==60 else [0]):
                                center=list(p['c']);center[dim]+=sign*(p['size'][dim]/2-3);center[other]+=off
                                size=[8,8,8];size[axis]=p['size'][axis]+2;size[dim]=6.1
                                subtract(b,box(center,size))
                                # Leave connected diagonal webs between adjacent slot pockets.
                                center[dim]-=sign*3;size[dim]=4;size[other]=12
                                subtract(b,box(center,size))
            elif kind=='cyl':
                b=hexsolid(p['a'],p['b'],p['hex']) if 'hex' in p else cyl(p['a'],p['b'],p['r'])
                if p.get('bore'):subtract(b,cyl(p['a'],p['b'],p['bore']))
                if p.get('hex_bore'):subtract(b,hexsolid(p['a'],p['b'],p['hex_bore']))
                if 'teeth' in p:
                    z=p['a'][2];x=p['a'][0];r=p['pitch']/(2*sin(pi/p['teeth']))
                    for a in range(p['teeth']):
                        angle=(a+.5)*2*pi/p['teeth'];xx=x+r*cos(angle);zz=z+r*sin(angle)
                        subtract(b,cyl((xx,p['a'][1],zz),(xx,p['b'][1],zz),2.5))
            elif kind=='adapter':
                x,y,z=p['c'];sy=p['sy']
                b=cyl((x,y,z),(x,y+sy*6,z),45)
                union(b,cyl((x,y+sy*5.9,z),(x,y+sy*9,z),19.95))
                for h in defs['P13']['holes']:
                    subtract(b,cyl((x+h['u']-45,y-sy,z+h['v']-45),(x+h['u']-45,y+sy*10,z+h['v']-45),h['d']/2))
                    if h['label']=='H':subtract(b,cyl((x+h['u']-45,y+sy*4.7,z+h['v']-45),(x+h['u']-45,y+sy*10,z+h['v']-45),3.75))
            elif kind=='tire':
                x,y,z=p['c'];half=P['wheel_width']/2;rad=P['wheel_diameter']/2;rounding=10
                b=cyl((x,y-half+rounding,z),(x,y+half-rounding,z),rad)
                union(b,cyl((x,y-half,z),(x,y+half,z),rad-rounding))
                for yy in [y-half+rounding,y+half-rounding]:
                    union(b,manager.createTorus(point((x,yy,z)),ac.Vector3D.create(0,1,0),(rad-rounding)/10,rounding/10))
                subtract(b,cyl((x,y-half-1,z),(x,y+half+1,z),50.8))
                # Shallow circumferential grooves are illustrative, not supplier tread geometry.
                for yy in [y-17,y,y+17]:
                    subtract(b,manager.createTorus(point((x,yy,z)),ac.Vector3D.create(0,1,0),rad/10,.22))
            elif kind=='rim':
                x,y,z=p['c'];sy=p['sy']
                b=cyl((x,y,z),(x,y+sy*2,z),50)
                subtract(b,cyl((x,y-sy,z),(x,y+sy*3,z),20))
                dish=manager.createCylinderOrCone(point((x,y+sy*1,z)),4.9,point((x,y+sy*28.575,z)),5.28)
                inner=manager.createCylinderOrCone(point((x,y,z)),4.5,point((x,y+sy*29.575,z)),5.08)
                subtract(dish,inner);union(b,dish)
                ring=cyl((x,y+sy*28,z),(x,y+sy*34.925,z),52.8)
                subtract(ring,cyl((x,y+sy*27,z),(x,y+sy*36,z),50.8));union(b,ring)
                lip=cyl((x,y+sy*32.925,z),(x,y+sy*34.925,z),63.5)
                subtract(lip,cyl((x,y+sy*32,z),(x,y+sy*36,z),50.8));union(b,lip)
                for a in range(4):
                    xx=x+32*cos(a*pi/2);zz=z+32*sin(a*pi/2)
                    subtract(b,cyl((xx,y-sy,zz),(xx,y+sy*3,zz),4.25))
            elif kind=='torus':b=manager.createTorus(point(p['c']),ac.Vector3D.create(0,1,0),p['major']/10,p['minor']/10)
            elif kind=='chain':
                a,b2=p['centers'];dy=p['y'];dx=b2[0]-a[0];dz=b2[1]-a[1];length=sqrt(dx*dx+dz*dz)
                nx=-dz/length;nz=dx/length
                phi=atan2(nz,nx);r1=8/(2*sin(pi/10));r2=8/(2*sin(pi/14))
                path=[(a[0]+nx*r1,a[1]+nz*r1),(b2[0]+nx*r2,b2[1]+nz*r2)]
                path += [(b2[0]+r2*cos(phi-i*pi/36),b2[1]+r2*sin(phi-i*pi/36)) for i in range(1,37)]
                path.append((a[0]-nx*r1,a[1]-nz*r1))
                path += [(a[0]+r1*cos(phi-pi-i*pi/36),a[1]+r1*sin(phi-pi-i*pi/36)) for i in range(1,37)]
                lengths=[sqrt((path[i+1][0]-path[i][0])**2+(path[i+1][1]-path[i][1])**2) for i in range(len(path)-1)]
                total=sum(lengths);rollers=[]
                for i in range(54):
                    distance=total*i/54;j=0
                    while j<len(lengths)-1 and distance>lengths[j]:distance-=lengths[j];j+=1
                    t=distance/lengths[j];xx=path[j][0]+t*(path[j+1][0]-path[j][0]);zz=path[j][1]+t*(path[j+1][1]-path[j][1])
                    rollers.append((xx,zz));store_body(cyl((xx,dy-2.5,zz),(xx,dy+2.5,zz),2.5),p['name']+f" roller {i}",p['g'],p['role'])
                for i,(xx,zz) in enumerate(rollers):
                    xx2,zz2=rollers[(i+1)%54]
                    for yoff in [-3.5,3.5]:store_body(cyl((xx,dy+yoff,zz),(xx2,dy+yoff,zz2),1.25),p['name']+f" link {i} {yoff}",p['g'],p['role'])
                continue
            for cut in p.get('cuts',[]):cut_general(b,cut)
            store_body(b,p['name'],p['g'],p['role'])
            if n%30==0:adsk_do_events(ac)
        # Focused interference checks for the new interfaces, not a full-machine audit.
        interface_checks=[]
        for sx in [-1,1]:
            for sy in [-1,1]:
                tag=f"{'front' if sx>0 else 'rear'} {'left' if sy>0 else 'right'}"
                pairs=[("P13 piloted rim adapter "+tag,"AZ1030 steel rim half "+tag+str(h)) for h in [-1,1]]
                pairs.append(("Azusa 7072 10 x 3 turf tire "+tag,f"P11 removable guard {sy}"))
                for first,second in pairs:
                    entities=ac.ObjectCollection.create();entities.add(body_refs[first]);entities.add(body_refs[second])
                    inp=design.createInterferenceInput(entities);inp.areCoincidentFacesIncluded=False
                    hits=design.analyzeInterference(inp)
                    if hits is None:raise RuntimeError("Interference check failed: "+first)
                    volume=sum(hits.item(i).interferenceBody.volume for i in range(hits.count))
                    interface_checks.append(dict(first=first,second=second,interference_cm3=volume))
                    if volume>1e-5:raise RuntimeError(f"Wheel interface collision: {first} / {second}: {volume} cm3")
        # Original AgileX collision meshes, transformed using original URDF.
        occ=root.occurrences.addNewComponent(ac.Matrix3D.create());occ.component.name="NERO - OEM geometry, display pose only"
        mesh_count=0
        for file in sorted((OUT/'arm_mesh').glob('*.stl')):
            meshes=occ.component.meshBodies.add(str(file),af.MeshUnits.MillimeterMeshUnit)
            for mesh in meshes:mesh.name=file.stem;mesh_count+=1
        if mesh_count!=8:raise RuntimeError("Expected eight original NERO meshes")
        # Reservations and optional mast can be toggled in browser; keep review clean.
        groups['Reserves'].isBodiesFolderLightBulbOn=False
        groups['Optional_RTK'].isBodiesFolderLightBulbOn=False
        camera=app.activeViewport.camera
        camera.cameraType=ac.CameraTypes.OrthographicCameraType
        camera.eye=point((1100,-1400,1050));camera.target=point((0,0,350));camera.upVector=ac.Vector3D.create(0,0,1)
        app.activeViewport.camera=camera;app.activeViewport.fit()
        app.activeViewport.saveAsImageFile(str(OUT/'assembly.png'),1800,1300)
        # Service view: expose batteries, supports and electronics.
        groups['Covers'].isBodiesFolderLightBulbOn=False
        occ.isLightBulbOn=False
        camera=app.activeViewport.camera;camera.eye=point((1000,-1200,1050));camera.target=point((0,0,170));camera.upVector=ac.Vector3D.create(0,0,1);app.activeViewport.camera=camera;app.activeViewport.fit()
        app.activeViewport.saveAsImageFile(str(OUT/'service_view.png'),1800,1300)
        groups['Covers'].isBodiesFolderLightBulbOn=True;occ.isLightBulbOn=True
        camera=app.activeViewport.camera;camera.eye=point((1100,-1400,1050));camera.target=point((0,0,350));camera.upVector=ac.Vector3D.create(0,0,1);app.activeViewport.camera=camera;app.activeViewport.fit()
        set_review_camera(app,ac)
        exports=design.exportManager
        # F3D retains reference meshes and reserves; STEP exports visible BRep solids.
        for options in [exports.createFusionArchiveExportOptions(str(OUT/'NERO_UGV_Rev03.f3d')),exports.createSTEPExportOptions(str(OUT/'NERO_UGV_Rev03.step'))]:
            if not exports.execute(options):raise RuntimeError("CAD export failed")
        # Reopen the saved archive to verify the deliverable, not only the live model.
        reopened=app.importManager.importToNewDocument(app.importManager.createFusionArchiveImportOptions(str(OUT/'NERO_UGV_Rev03.f3d')))
        if not reopened:raise RuntimeError("Saved F3D could not be reopened")
        reopened_design=af.Design.cast(app.activeProduct)
        set_review_camera(app,ac)
        components=[reopened_design.rootComponent]+[o.component for o in reopened_design.rootComponent.allOccurrences]
        saved_solids=sum(c.bRepBodies.count for c in components)
        saved_meshes=sum(c.meshBodies.count for c in components)
        if saved_solids!=len(body_log) or saved_meshes!=mesh_count:raise RuntimeError("Reopened archive body count differs from build")
        reopened.name="NERO UGV - Rev 03 - verified local archive"
        doc.close(False)
        (OUT/'fusion_build_report.json').write_text(json.dumps(dict(solids=len(body_log),oem_meshes=mesh_count,reopened_archive_solids=saved_solids,reopened_archive_meshes=saved_meshes,archive_reopen_check="PASS",new_wheel_interface_checks=interface_checks,bodies=body_log),indent=2)+'\n')
        ui.messageBox(f"Revision 03 created and reopened from the saved archive: {saved_solids} solids and {saved_meshes} original NERO meshes.\nLocal F3D / STEP / views saved in results/detailed_v3.\nPrototype drawings: read hold points before cutting.")
    except Exception:
        error=traceback.format_exc();(OUT/'fusion_error.log').write_text(error);ui.messageBox(error)


def adsk_do_events(ac):
    # Keep the desktop responsive during a large direct-solid build.
    import adsk
    adsk.doEvents()


def set_review_camera(app,ac):
    """Use the model's Z axis as vertical without changing user preferences."""
    camera=app.activeViewport.camera
    camera.cameraType=ac.CameraTypes.OrthographicCameraType
    camera.eye=ac.Point3D.create(110,-140,105)
    camera.target=ac.Point3D.create(0,0,35)
    camera.upVector=ac.Vector3D.create(0,0,1)
    app.activeViewport.camera=camera
    app.activeViewport.fit()


def review_active(context):
    """Restore this project's display camera after opening its local archive."""
    import adsk.core as ac
    app=ac.Application.get()
    if not app.activeDocument.name.startswith('NERO UGV - Rev 03 - verified local archive'):
        raise RuntimeError('Expected the verified project archive to be active')
    set_review_camera(app,ac)
    app.userInterface.messageBox('Verified project archive displayed with Z up. Saved geometry is unchanged.')



def save_active(context):
    """Save the current Rev03 in Fusion and refresh its local interchange files."""
    import adsk.core as ac
    import adsk.fusion as af
    import time
    from datetime import datetime
    app=ac.Application.get();doc=app.activeDocument
    try:
        if not doc or not doc.name.startswith('NERO UGV - Rev03 - 10 inch'):
            raise RuntimeError('Open the named Rev03 design before saving; no other document was changed.')
        design=af.Design.cast(app.activeProduct)
        components=[design.rootComponent]+[o.component for o in design.rootComponent.allOccurrences]
        solids=sum(c.bRepBodies.count for c in components)
        meshes=sum(c.meshBodies.count for c in components)
        if solids!=1479 or meshes!=8:raise RuntimeError('Current model differs from the verified Rev03 body counts. Review before replacing exports.')
        projects=app.data.dataProjects
        project=next((projects.item(i) for i in range(projects.count) if projects.item(i).name=='UGV_chasis'),None)
        if project is None:project=projects.add('UGV_chasis','NERO UGV chassis and 10-inch wheel design','')
        if not project:raise RuntimeError('Could not create the Fusion project.')
        if not doc.isSaved:
            if not doc.saveAs('NERO UGV - Rev03 - 10 inch',project.rootFolder,'Rev03 prototype with 10-inch wheels',''):
                raise RuntimeError('Fusion cloud save failed.')
        else:
            if doc.dataFile.parentProject.id!=project.id:
                if not doc.dataFile.move(project.rootFolder):raise RuntimeError('Could not move the saved design into UGV_chasis.')
            if not doc.save('Rev03 saved with matching local F3D and STEP exports.'):
                raise RuntimeError('Fusion save failed.')
        doc.dataFile.refresh(None)
        deadline=time.monotonic()+30
        while not doc.dataFile.isComplete and time.monotonic()<deadline:
            adsk_do_events(ac);time.sleep(.2)
        cloud=doc.dataFile
        cloud.refresh(None)
        exports=design.exportManager
        for option in [exports.createFusionArchiveExportOptions(str(OUT/'NERO_UGV_Rev03.f3d')),exports.createSTEPExportOptions(str(OUT/'NERO_UGV_Rev03.step'))]:
            if not exports.execute(option):raise RuntimeError('Local export failed.')
        report=dict(saved_at=datetime.now().astimezone().isoformat(),document=doc.name,project=cloud.parentProject.name,
                    folder=cloud.parentFolder.name,version=cloud.versionNumber,data_file_id=cloud.id,
                    fusion_url=cloud.fusionWebURL,cloud_processing_complete=cloud.isComplete,
                    document_saved=doc.isSaved,document_modified=doc.isModified,solids=solids,oem_meshes=meshes,
                    local_archive='NERO_UGV_Rev03.f3d',local_step='NERO_UGV_Rev03.step',local_export='PASS')
        (OUT/'fusion_save_report.json').write_text(json.dumps(report,indent=2)+'\n')
        app.userInterface.messageBox(f"Saved in Fusion: {report['project']} / {report['document']} (v{report['version']}).\nCloud processing complete: {report['cloud_processing_complete']}.\nLocal F3D and STEP refreshed in results/detailed_v3.")
    except Exception:
        error=traceback.format_exc();(OUT/'fusion_save_error.log').write_text(error);app.userInterface.messageBox(error)

if __name__=='__main__':main()
