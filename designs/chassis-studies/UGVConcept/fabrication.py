"""Create the purchasing and fabrication packet from revision 3 dimensions."""
from pathlib import Path
from collections import defaultdict
from html import escape
import json
from math import pi, cos, sin
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor, white
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, Table, TableStyle
from detailed import ROOT, OUT, P, GROUND_LIFT, plate_definitions, check

DATE="2026-10-14"
SOURCES={
 "wheel":"https://www.bmikarts.com/300-x-4-Turf-Tire_p_4040.html",
 "tube":"https://www.bmikarts.com/300-x-4-Inner-Tube_p_4106.html",
 "rim":"https://azusaparts.com/product/4-wheel-steel-assembly-with-1-live-axle-hub-2-piece-rim-2-34-wide/",
 "rimdrawing":"https://azusaeng.com/product/4-multi-purpose-steel-wheels/",
 "tirecatalog":"https://azusaeng.com/wp-content/uploads/2019/06/AZCatalogJune2019.pdf",
 "bearing":"https://andymark.com/products/1-2-in-hex-id-1-125-in-od-shielded-flanged-bearing-fr8zz-hexhd",
 "shaft":"https://andymark.com/products/1-2-in-steel-hex-shaft-stock",
 "motor":"https://www.gobilda.com/5303-series-saturn-planetary-gear-motor-139-1-ratio-24mm-length-8mm-rex-shaft-130-rpm-3-3-5v-encoder/",
 "pinion":"https://www.gobilda.com/3307-series-8mm-pitch-steel-set-screw-sprocket-8mm-rex-bore-10-tooth/",
 "sprocket":"https://www.gobilda.com/8mm-pitch-steel-hub-mount-sprocket-14mm-bore-14-tooth/",
 "hub":"https://www.gobilda.com/1310-series-hyper-hub-1-2-hex-bore/",
 "chain":"https://www.gobilda.com/8mm-pitch-steel-chain-1-meter-length/",
 "frame30":"https://www.tnutz.com/product/exm-3030/",
 "frame60":"https://www.tnutz.com/product/exm-3060/",
 "bracket":"https://www.tnutz.com/product/cb-030-a/",
 "combo":"https://www.tnutz.com/product/combo-030-b/",
 "tnut":"https://www.tnutz.com/product/st-030/",
 "nero":"https://global.agilex.ai/products/nero",
 "nerocad":"https://github.com/agilexrobotics/agx_arm_urdf",
 "manual":"https://device.report/m/e4a1f4677089345f4f41362cab378d66a027223cbb746da1ac1ca1ac08bf0e31",
 "battery":"https://zeeebattery.com/products/zeee-4s-lipo-battery-10000mah-14-8v-120c-ec5",
 "pi":"https://pip.raspberrypi.com/categories/892-raspberry-pi-5",
 "metal":"https://www.onlinemetals.com/en/buy/aluminum",
 "hardware":"https://www.mcmaster.com/screws/",
}
# Prices are observed catalog values, not checkout quotations. Allowances tagged.
BOM=[
 ("B01",4,"Azusa 7072 / BMI AZ7072","3.00 x 4 turf tire, 4 ply; catalog OD254 x width76.2 mm",14.95,"wheel","Tire only; tube and rim separate"),
 ("B11",4,"Azusa 7128 / BMI AZ7128","3.00 x 4 inner tube, bent valve stem",8.95,"tube","Use tube with split rim; avoid pinching"),
 ("B12",4,"Azusa 1030 wheel assembly","4 in split steel rim, 40 mm center hole, 4 holes / 64 mm BCD",39.95,"rim","Use rim halves; included 1 in keyed hub is NOT used"),
 ("B02",8,"AndyMark am-2986","FR8ZZ-HexHD flanged bearing, 1/2 in hex x 1.125 in OD",4.,"bearing","Listed; order 2 spare if desired"),
 ("B03",1,"AndyMark am-0856 family","47 in long, 1/2 in AF, 1018 steel hex stock; choose 47 in",20.,"shaft","Allowance at top of listed $6.70-20 range"),
 ("B04",4,"goBILDA 3307-4008-0010","10T 05B steel sprocket, 8 mm REX bore",9.99,"pinion","Listed; supplied set screws"),
 ("B05",4,"goBILDA 3310-0014-0014","14T steel sprocket; machine bore from 14 to 15.0 mm",9.99,"sprocket","Listed; MODIFICATION REQUIRED"),
 ("B06",8,"goBILDA 1310-0016-2500","1/2 in HEX Hyper Hub; 16 x 16 mm square bolt pattern",7.99,"hub","4 sprocket hubs + 4 wheel hubs; not round bore"),
 ("B07",3,"goBILDA 3308-0008-1000","05B steel chain, 1 m each, includes connecting links",11.99,"chain","2 m used; 1 m spare"),
 ("B08",28,"TNUTZ CB-030-A","27 x 27 x 28 corner gusset, 30 series slot 8",1.65,"bracket","24 installed + 4 spare"),
 ("B09",120,"TNUTZ COMBO-030-B","M6 x 12 button screw plus ST-030 T-nut",.80,"combo","Use longer screws where specified below"),
 ("B10",20,"TNUTZ ST-030, M4 option","M4 x 0.7, 30 series / slot 8 T-nut",.65,"tnut","Allowance; verify variant price"),
]
STOCK=[
 ("R01","4 bars","TNUTZ EXM-3030, 48 in (1219.2 mm) each","Each bar: 650 + 400 + 91 mm; allow 3 mm saw kerf. No end tapping."),
 ("R02","1 bar","TNUTZ EXM-3060, 36 in (914.4 mm)","Cut 2 x 400; install 60 mm dimension vertically."),
 ("R03","1 plate","6061-T6 aluminum, 700 x 650 x 6 mm","P01 x2, P02 x4, P12 x4. Waterjet rough or saw/mill."),
 ("R04","1 plate","6061-T6 aluminum, 250 x 500 x 10 mm","P03 x1, finish 220 x 460 x 10."),
 ("R05","1 sheet","5052-H32 aluminum, 1250 x 650 x 3 mm","P04 x1; P05 x2; P06 x2; P07 x2. P08 use a 60 x 60 x 3 6061 offcut."),
 ("R06","1 sheet","5052-H32 aluminum, 1250 x 750 x 2 mm","P09 x2, P10 x8, P11 x2, guard top/bottom/end strips."),
 ("R07","1 m","6061-T6 round bar, 16 mm diameter","L03 x16; 44 mm each plus saw/parting allowance."),
 ("R08","0.5 m","6061-T6 round bar, 12 mm diameter","L02 x8; 32 mm each."),
 ("R09","0.20 m","6061-T6 round bar, 18 mm diameter","Turn OD to 17; L04 x4; nominal 26.40 mm. Buy 0.10 and 0.20 mm shims, ID15 x OD17, 10 each."),
 ("R10","0.1 m","1018 steel round bar, 18 mm diameter","Turn OD to 17; L05 x8; face to 2 mm thickness, drill 6.6."),
 ("R11","1 m","6061 angle, 15 x 15 x 2 mm","20 guard clips x25 mm; use offcut for brackets if needed."),
 ("R12","0.1 m","6061 round bar, 8 mm diameter","L06 x8 battery spacers: OD8, ID4.5, L6.00."),
 ("R13","1 plate","6061-T6, 200 x 200 x 10 mm","Saw 4 blanks ~95 x95; turn P13 OD90, flange 6 + pilot 3. Finish 9 overall."),
]
FASTENERS=[
 ("M6 x 12 BHCS + T-nut",120,"B09 order includes spares; 48 frame-joint screws, side plates and module mounts. Check slot engagement."),
 ("M6 x 65 ISO 4762, class 8.8",16,"Bearing cages: 8 upper screws into side-rail T-nuts, 8 lower screws with washers and locknuts."),
 ("M6 x 40 ISO 4762, class 8.8",8,"Belly pan: 3 mm pan + 32 mm spacer + approximately 5 mm T-nut engagement."),
 ("M6 x 20 ISO 4762, class 8.8",6,"10 mm arm bridge to crossmember T-nuts. Check protrusion into slot."),
 ("M6 x 14 ISO 4762 + washer",16,"Sliding motor carriages; 6 mm carriage + 1.6 mm washer + 6.4 mm engagement."),
 ("M6 x 10 ISO 7380",8,"Four per removable top panel; use B09 T-nuts."),
 ("M6 x 12 ISO 4762",8,"Axle ends; custom OD17 x ID6.6 x 2 retaining washers. Medium-strength threadlocker."),
 ("M6 ISO 7089 washers / locknuts",40,"At least 16 carriage washers and 16 cage washers; 8 ISO 10511 M6 locknuts for lower ties."),
 ("M4 x 12 ISO 4762",56,"16 motor screws: 6 mm engagement in 10 mm-deep holes. Remaining 40 for guard angle clips, with 40 M4 locknuts and washers."),
 ("M4 x 12 ISO 4762",16,"P13 to wheel HyperHub: recessed in 7.5 x4.3 counterbores; 4.7 mm grip +7.3 mm engagement. Verify hub thread depth."),
 ("M8 x 25 + washers / locknuts",16,"PROVISIONAL rim bolts, class8.8. 32 washers, 16 ISO10511 nuts. HOLD size/length to received rim holes and web stack."),
 ("M4 x 14 ISO 4762",16,"Sprocket to hex hub; verify no bolt bottoms in hub. Trim/replace after dry assembly if necessary."),
 ("M3 x 8 ISO 4762",32,"Four per bearing retainer; clean M3 through threads in P01/P02."),
 ("M4 x 8 / M4 x 10 screws",60,"40 x M4x8: IMU, end panels, guards + spares. 20 x M4x10: electronics standoffs + spares."),
 ("M4 Al standoff, L40, OD8",12,"8 female-female electronics; 4 male-female IMU (male stud 5 mm into P03). No nylon for IMU supports."),
 ("M2.5 standoff / M2.5 x 6",4,"10 mm female-female standoff; 8 screws and washers for Pi board."),
 ("M5 x 12 ISO 4762",4,"HOLD: NERO underside screws; nominal 7 mm engagement after counterbore. Confirm OEM acceptance."),
 ("M4 male-female Al standoff",10,"55 mm body, OD8; 5 mm male stud into P01. Guard at y291. Female-female alternative requires ten M4x10 threaded studs."),
 ("M4 x 20 + M4 locknuts",8,"Battery trays: 3 mm tray + 6 mm spacer + 3 mm pan. Add 8 washers below pan."),
]


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    report=check();defs=plate_definitions()
    pdf=OUT/'NERO_UGV_build_packet.pdf'
    c=canvas.Canvas(str(pdf),pagesize=(792,612));c.setTitle('NERO UGV - Rev 03 purchasing and shop packet')
    navy=HexColor('#203448');teal=HexColor('#127b86');orange=HexColor('#b56b16');light=HexColor('#eef3f6')
    page=0
    def para(txt,x,y,w,size=10,color=navy):
        style=ParagraphStyle('body',fontName='Helvetica',fontSize=size,leading=size*1.28,textColor=color)
        p=Paragraph(txt,style);_,h=p.wrap(w,600);p.drawOn(c,x,y-h);return y-h-7
    def begin(title,subtitle=''):
        nonlocal page
        page+=1;c.setFillColor(navy);c.rect(0,566,792,46,fill=1,stroke=0)
        c.setFillColor(white);c.setFont('Helvetica-Bold',18);c.drawString(34,582,title)
        c.setFillColor(navy);c.setFont('Helvetica',9);c.drawString(34,548,subtitle)
        c.setStrokeColor(HexColor('#c3cfd8'));c.line(34,34,758,34)
        c.setFont('Helvetica',8);c.drawString(34,20,f'NERO UGV | Rev 03 | {DATE} | mm unless noted | PROTOTYPE REVIEW')
        c.drawRightString(758,20,str(page))
    def end():c.showPage()
    def table(rows,widths,x=34,y=520,size=9):
        style=ParagraphStyle('cell',fontName='Helvetica',fontSize=size,leading=size*1.23,textColor=navy)
        cells=[[Paragraph(str(v),style) for v in row] for row in rows]
        t=Table(cells,colWidths=widths,hAlign='LEFT')
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),light),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),6),('RIGHTPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5),('LINEBELOW',(0,0),(-1,-1),.35,HexColor('#cad4dc'))]))
        _,h=t.wrap(sum(widths),600)
        if y-h<42:raise ValueError(f'Table overflows page {page}: bottom {y-h}')
        t.drawOn(c,x,y-h);return y-h-12
    begin('NERO UGV / detailed mechanical package','4WD pneumatic skid steer | university-shop fabrication | mechanical budget $1,000-$2,000')
    if (OUT/'assembly.png').exists():c.drawImage(str(OUT/'assembly.png'),25,150,width=460,height=350,preserveAspectRatio=True,anchor='c')
    y=520
    for txt in ["<b>Fixed equipment</b><br/>AgileX NERO; two Zeee 4S 10 Ah EC5 packs; Raspberry Pi 5.",
                "<b>Selected drive</b><br/>Four 24 V Saturn 5303-2402-0139 gearmotors, 10:14 steel-chain reduction, bearing-supported 1/2 in hex axles.",
                "<b>Envelope</b><br/>650 x 460 frame; 754 x 760.2 overall. 500 wheelbase; 684 wheel track. Arm deck at Z316.48.",
                "<b>Budget basis</b><br/>About $1,740 target mechanical spend, with $1,500-$2,000 planning range. University labor assumed available; motors/electronics excluded."]:
        y=para(txt,500,y,250,11)
    para('<b>Prototype package, not a released machine:</b> includes 13 part drawings, 1:1 DXFs, purchased-part specifications, stock cutting, lathe work and assembly sequence. Inspect one complete wheel module before machining the remaining three. The rim adapter, NERO mounting holes and axle spacer finish lengths have explicit hold points.',34,127,724,11)
    end()
    begin('File guide / start here','Current files live in UGV_chasis/results/detailed_v3/. Keep this folder together when copying the project.')
    save_path=OUT/'fusion_save_report.json'
    saved=json.loads(save_path.read_text()) if save_path.exists() else {}
    if saved:
        y=para(f'<b>Fusion working copy:</b> project <b>{escape(saved["project"])}</b> / design <b>{escape(saved["document"])}</b>. Open it from Fusion Data Panel to continue editing. The saved record is version {saved["version"]}; later saves can increase that number.',34,520,724,11)
    else:y=para('Use the local F3D as the editable design archive. Save an opened copy into your Fusion project to continue editing.',34,520,724,11)
    rows=[['File in detailed_v3/','What you should do with it'],
          ['NERO_UGV_Rev03.f3d','Editable local Fusion backup. In Fusion use File > Open > Open from my computer. Includes solid components, hidden equipment spaces and NERO display meshes. Use the cloud design for everyday edits; this archive is a saved snapshot.'],
          ['NERO_UGV_Rev03.step','Give to a machinist or another CAD user for 3D fit and quotation. Import in their CAD program. It contains visible solid geometry, but omits NERO meshes, hidden reserves and the optional mast. It is not a toolpath or a complete manufacturing drawing.'],
          ['NERO_UGV_build_packet.pdf','Read this first. Print or send with the drawings. Use its quantities, material grades, tolerances, machining notes and hold points. Do not measure dimensions from a printed illustration.'],
          ['shop_files.zip','Unzip before use. Send this package to the university shop for review: it contains this PDF, 13 DXFs, part definitions, purchasing/check reports and verification. Send STEP separately if the shop wants a 3D model. F3D and source code are not inside this ZIP.'],
          ['assembly.png','Overall visual reference. Open in Preview or include in discussions; do not use it for dimensions or machining.'],
          ['service_view.png','Cover-off visual reference showing access to batteries and electronics. Use alongside the assembly sequence; no dimensional authority.']]
    y=table(rows,[205,519],y=y,size=9)
    para('<b>Suggested order:</b> read the hold points; order one wheel/rim/hub set; measure it; finish one wheel module; then release the remaining three. For the shop, start with this PDF + DXFs, and add STEP when needed.',34,y,724,9)
    end()
    begin('File guide / every DXF drawing','All 13 DXFs are in detailed_v3/dxf/. Millimetres, nominal 1:1 geometry; quantities are parts, not file copies.')
    actions={
      'P01':'Rough-cut two plates; fixture-bore axle seats with P02; tap marked holes.',
      'P02':'Rough-cut four supports; match-bore with P01 and check spacer faces.',
      'P03':'Cut/mill the bridge. HOLD NERO holes and underside counterbores until the arm interface is checked.',
      'P04':'Cut the belly pan; drill mounting/drain holes and deburr battery-facing edges.',
      'P05':'Cut two trays and strap slots; deburr, then add foam and soft stops.',
      'P06':'Cut two removable covers with separate vent slots; deburr and fit to frame.',
      'P07':'Cut two electronics plates. Pi pattern is fixed; add driver holes only after module selection.',
      'P08':'Cut the rigid IMU plate; drill sensor-specific holes only after choosing the IMU.',
      'P09':'Cut two end panels; fit grommets. Add disconnect/E-stop openings after selecting hardware.',
      'P10':'Cut eight circular bearing retainers; central opening must clear the rotating inner race.',
      'P11':'Cut two guard faces; make the separate strips and clips listed later in this packet.',
      'P12':'Mill four motor carriages, slots and mounting holes; verify motor boss and adjustment range.',
      'P13':'Face layout only. Turn the stepped adapter using its section sheet, then drill/counterbore. HOLD rim holes and pilot fit until the received rim is measured.'}
    rows=[['File','Qty / material / thickness','Shop action']]
    for code,d in defs.items():
        thick='6 flange / 9 overall' if code=='P13' else f'{d["t"]:g} mm'
        rows.append([f'{code}.dxf',f'{d["qty"]} / {d["material"]} / {thick}',actions[code]])
    y=table(rows,[70,210,444],size=8.5)
    para('<b>Import check:</b> verify P01 overall length is 650 mm before cutting. CUT = nominal outline/clearance geometry; MACHINE = finish-bore or tap operations; HOLD_ARM and HOLD_RIM = unresolved interfaces; TURN = P13 pilot reference; COUNTERBORE = recess outlines. Do not send every layer as a through-cut. No kerf, feeds, speeds or machine program is supplied. Lathe shafts/spacers and guard strips are dimensioned in the PDF; they do not have individual DXFs.',34,y,724,9)
    end()
    begin('File guide / reports and arm meshes','These files explain or reproduce the design. Normal purchasing and machining can be done from the PDF and DXFs.')
    rows=[['File in detailed_v3/','Purpose / what to do'],
          ['procurement.json','Structured purchasing list: quantities, selections, sources, stock and cost allowances. Open as text or import into another tool if desired. Use the readable PDF tables for normal ordering; check current vendor price and availability.'],
          ['plate_definitions.json','Structured dimensions, hole coordinates and notes used to create the DXFs/CAD. Keep for regeneration and cross-checking. Do not edit this generated file alone: change the source, regenerate and review all outputs together.'],
          ['design_checks.json','Assumptions and calculation results, including dimensions, chain length, loads and posed arm bounds. Read when evaluating a design change. These checks do not establish an operating rating.'],
          ['fusion_build_report.json','Record of the Rev03 build, original archive-reopen check, solid counts/volumes and 12 targeted interference checks. Keep for traceability. It is not a full collision or strength report.'],
          ['fusion_save_report.json','Most recent Fusion cloud save/export record: design name, project, version, cloud processing status and local file names. Useful for finding the correct working copy; it is not a CAD model.'],
          ['verification.json','Delivery checks and SHA-256 file fingerprints. Keep with the package so a reviewer can identify the exact tested files. Regenerate after changing any deliverable; it does not certify physical safety.'],
          ['arm_mesh/base_link.stl','Posed NERO base display mesh in millimetres. Already included in F3D. Keep for scripted rebuilds; not a custom part to manufacture.'],
          ['arm_mesh/link1.stl, link2.stl, link3.stl, link4.stl, link5.stl, link6.stl, link7.stl','Posed NERO link display meshes in millimetres. Same action for each: retain as assembly reference; import only if a mesh viewer is needed. These are one display pose, not a moving mechanism or precision arm-interface model.']]
    table(rows,[217,507],size=9)
    end()
    begin('File guide / project sources and older versions','Keep the project root intact for future work. The university shop normally does not need these maintenance files.')
    rows=[['Project path / file','What to do with it'],
          ['README.md','Start here for the readable design summary, purchasing links and regeneration notes.'],
          ['PROJECT_STATE.md','Continuity record: latest work, checks, unresolved issues and next steps. Read the newest entry first; older entries are history.'],
          ['UGVConcept/UGVConcept.py + UGVConcept.manifest','Fusion script entry and registration settings. Keep together in this folder. Running the default entry creates a NEW design and replaces generated Rev03 outputs; it does not update hand edits in the cloud design. Do not run it merely to open the saved model.'],
          ['UGVConcept/detailed.py','Geometry, equipment positions, DXFs, arm pose and checks. A designer changes this when revising the generated design. Its save_active helper can save/export an existing named Rev03 without rebuilding it.'],
          ['UGVConcept/fabrication.py','Creates this PDF, the purchasing JSON and README. Run after the design data/images are ready. It writes documentation, not the live Fusion geometry.'],
          ['references/*.step and matching *.zip','Supplier motor/hub/sprocket CAD and original download archives. STEP can be opened for interface inspection; ZIP is its preserved source download. These are purchased parts, not orders to machine copies.'],
          ['references/*datasheet.pdf, pi5_mechanical.pdf, Azusa_catalog_2019.pdf','Supplier dimensions and specifications. Use to verify interfaces and ratings; the dated catalog is reference evidence, not a current stock/price promise.'],
          ['references/nero_*.stl, nero_description.urdf, NERO_LICENSE','Original NERO meshes, link-transform description and license. Preserve unchanged as source references; posed assembly meshes are generated separately.'],
          ['results/detailed_v2/ and source_snapshot.zip','Previous smaller-wheel revision and its source backup. Keep for comparison/recovery. Do not mix its axle dimensions, purchases or packet with Rev03.'],
          ['results/wheel_size_study/; older concept files in results/','Historical comparison images/data and early concept exports. Optional background only; detailed_v3 is the current fabrication basis.'],
          ['tmp/ and __pycache__/','Temporary downloads, PDF previews, one-off checks and Python cache. Not deliverables or required shop inputs. Retain during work; omit from a shop handoff.']]
    y=table(rows,[240,484],size=8.5)
    para('<b>After future edits:</b> save the working design in Fusion, export a fresh local F3D/STEP, update the relevant drawings and packet, rerun checks, then refresh the shop ZIP. Cloud edits and local exports are separate snapshots; neither automatically updates the other. Preserve a dated copy before regenerating files that contain manual changes.',34,y,724,9)
    end()
    begin('Assembly dimensions and equipment layout','Plan and side projections | millimetres | arm omitted from envelope | sketch is dimensioned, not to scale')
    def label(text,x,y,size=9):
        c.setFillColor(navy);c.setFont('Helvetica',size);c.drawString(x,y,text)
    def dim(x1,y1,x2,y2,text):
        c.setStrokeColor(navy);c.setFillColor(navy);c.setLineWidth(.6);c.line(x1,y1,x2,y2)
        if abs(y2-y1)<.1:
            for xx in [x1,x2]:c.line(xx,y1-4,xx,y1+4)
            c.setFont('Helvetica',9);c.drawCentredString((x1+x2)/2,y1+6,text)
        else:
            for yy in [y1,y2]:c.line(x1-4,yy,x1+4,yy)
            c.saveState();c.translate(x1-7,(y1+y2)/2);c.rotate(90);c.setFont('Helvetica',9);c.drawCentredString(0,0,text);c.restoreState()
    scale=.43;cx,cy=212,328
    def planbox(x,y,w,h,color):
        c.setFillColor(color);c.setStrokeColor(navy);c.rect(cx+(x-w/2)*scale,cy+(y-h/2)*scale,w*scale,h*scale,fill=1,stroke=1)
    planbox(0,0,650,460,light)
    for xx in [-250,250]:
        for yy in [-342,342]:planbox(xx,yy,254,76.2,HexColor('#637581'))
    for xx in [-230,230]:planbox(xx,0,150,150,HexColor('#bddcd5'))
    for yy in [-50,50]:planbox(0,yy,169,48,HexColor('#78a7ca'))
    for yy in [-155,155]:planbox(0,yy,140,90,HexColor('#d9d2e6'))
    c.setDash(4,3);c.setStrokeColor(orange);c.rect(cx-110*scale,cy-230*scale,220*scale,460*scale,fill=0,stroke=1);c.setDash()
    label('PLAN / covers removed',63,510,11)
    label('Pi 5',cx-122,cy-3);label('Drivers',cx+77,cy-3)
    label('2 batteries',cx-25,cy-3,8)
    label('RTK / power',cx-27,cy+64,8);label('Power / RTK',cx-27,cy-69,8)
    label('+X / FRONT  >',250,135,9)
    dim(cx-325*scale,cy+381*scale,cx+325*scale,cy+381*scale,'650 frame')
    dim(cx-250*scale,cy-386*scale,cx+250*scale,cy-386*scale,'500 wheelbase')
    dim(cx-391*scale,cy-342*scale,cx-391*scale,cy+342*scale,'684 wheel centers')
    label('Dashed orange: arm bridge above batteries',64,112,8)
    # Side view shares X/Z coordinates with the solid model.
    sx0,sz0,ss=585,274,.43
    c.setFillColor(light);c.setStrokeColor(navy)
    c.rect(sx0-325*ss,sz0+92.48*ss,650*ss,214*ss,fill=1,stroke=1)
    c.setFillColor(orange);c.rect(sx0-110*ss,sz0+306.48*ss,220*ss,10*ss,fill=1,stroke=1)
    for xx in [-250,250]:
        c.setFillColor(HexColor('#637581'));c.circle(sx0+xx*ss,sz0+127*ss,127*ss,fill=1,stroke=1)
        c.setFillColor(white);c.circle(sx0+xx*ss,sz0+127*ss,8*ss,fill=1,stroke=1)
    c.setStrokeColor(navy);c.line(421,sz0,751,sz0)
    label('SIDE / nominal unloaded tire',429,510,11)
    dim(sx0-377*ss,sz0-25,sx0+377*ss,sz0-25,'754 tire length')
    dim(758,sz0,758,sz0+316.48*ss,'316.48 arm mounting face')
    para('<b>Ground clearance:</b> side plate 92.48; closed guard bottom 90.48; belly pan 120.48. Tire radius 127; diameter 254. Loaded tires will reduce these values.<br/><br/><b>Width:</b> tire envelope 760.2; axle screws lie inside it. Nominal gap to guard screw heads 7.7. Check loaded bulge; require >=5 mm measured clearance. Check actual door openings.<br/><br/><b>Arm bridge:</b> 220 x 460 x 10 on two 30 x 60 crossmembers, with their centers at X +/-80.',421,223,320,10)
    end()
    for group,title in [(BOM[:6],'Buy / wheels, tires and axle supports'),(BOM[6:],'Buy / transmission and frame hardware')]:
        begin(title,'Catalog pages checked 2026-10-14. Listed prices are not checkout quotes or confirmed shipment dates. Links are clickable.')
        rows=[['ID / qty','Supplier / exact selection','Purpose / required option','Unit / extended USD']]
        for code,qty,part,desc,price,key,note in group:
            rows.append([f'{code}<br/><b>{qty}</b>',f'<link href="{SOURCES[key]}" color="#127b86">{escape(part)}</link>',escape(desc)+f'<br/><font size="8">{escape(note)}</font>',f'${price:.2f}<br/>${qty*price:.2f}'])
        y=table(rows,[55,191,384,94],size=10)
        para(f'<b>Combined purchased-hardware subtotal: ${sum(x[1]*x[4] for x in BOM):.2f}.</b> Order one tire/tube/rim/hub set for first fit, then the remaining three. AZ1030 includes an unused 1 inch hub: P13 and the hex HyperHub replace it. 05B chain is 8 mm pitch; #25 is incompatible.',34,y,724,10)
        end()
    begin('Order stock / then cut and machine','Request these exact material grades and metric finished thicknesses from the university stockroom or a metal supplier.')
    y=table([['Stock','Order quantity','Exact material / blank','Cut allocation']]+[list(x) for x in STOCK],[43,75,270,336],size=8.5)
    para(f'Metal supplier option: <link href="{SOURCES["metal"]}" color="#127b86">OnlineMetals aluminum stock</link>. These are dimension-based RFQ lines, not verified stocked SKUs. If only imperial plate is offered, revise the CAD stack for 1/4 in = 6.35 mm and 1/8 in = 3.175 mm; do not silently substitute thicknesses. Milling 1/4 in stock to 6.00 mm is acceptable.',34,y,724,9)
    end()
    begin('Motor selection and budget','Motors are now selected with user authorization; motor cost stays outside the mechanical budget.')
    y=para(f'<b>Order four:</b> <link href="{SOURCES["motor"]}" color="#127b86">goBILDA Saturn 5303-2402-0139</link>, 24 V, 139:1, 130 rpm no-load, 8 mm REX shaft 23.5 mm long, quadrature encoder. Listed $59.99 each ($239.96 total, excluded). The interface is four M4 holes on a 16 x 16 square; tapped depth 10 mm. P12 uses M4 x 12 through 6 mm plate.',34,520,724,11)
    y=para('<b>What the choice means:</b> 10T motor / 14T wheel gives 1.4:1 reduction and approximately 1.235 m/s no-load at 24 V. Start commissioning at 0.3 m/s, arm stowed. This is a proposed initial test setting, not a validated safe speed. Rated output is about 8.55 Nm at 107 rpm and 11 A, but the manufacturer specifies 25% on / 75% off and maximum 15 minutes continuous at that rated point. Current limiting and temperature tests are required; do not size the drivetrain from stall torque.',34,y,724,10)
    rows=[['Mechanical cost group','Planning USD','Basis'],['B01-B12 hardware',f'{sum(x[1]*x[4] for x in BOM):.2f}','Listed prices plus shaft / M4 T-nut allowance'],['Extrusion stock R01-R02','110','Allowance; confirm selected length price and shipping'],['Sheet and plate R03-R06, R13','490','RFQ allowance; shop offcuts may reduce this'],['Round stock / shims','45','Allowance'],['Remaining screws, standoffs, washers','120','Allowance; see fastener schedule'],['Straps, foam, grommets, edge trim','40','Allowance'],['Consumables / chain tool','40','Allowance'],['Shipping, tax and contingency','250','Allowance'],['Target mechanical total',f'{sum(x[1]*x[4] for x in BOM)+1095:.2f}','University machining labor $0 assumed; no outside-shop quote']]
    table(rows,[275,105,344],y=y-4,size=9)
    end()
    begin('Fasteners and small hardware / 1','Standards are purchase specifications where supplier SKUs are not fixed. Buy modest spares, not whole assortment kits.')
    y=table([['Specification','Qty','Allocation / fitting note']]+[list(x) for x in FASTENERS[:8]],[230,42,452],size=10)
    para('Use zinc-plated steel, class 8.8 for M6 structural screws, and matching washers. Confirm screw tips do not bottom in extrusion slots. Tightening torque depends on the chosen T-nut and bracket supplier; use their limit and witness-mark every structural screw after tightening.',34,y,724,10)
    end()
    begin('Fasteners and small hardware / 2','The BOM includes components that are simplified or omitted from the visual model, such as washers and cable hardware.')
    y=table([['Specification','Qty','Allocation / fitting note']]+[list(x) for x in FASTENERS[8:16]],[230,42,452],size=9)
    para('Also order four 20 x 300 mm hook-and-loop cinch straps, 2 mm closed-cell foam sheet, soft edge trim for 2-3 mm sheet, two split grommets for 25 mm holes and two for 20 mm holes, cable P-clips and M4 hardware. Select grommets by measured panel thickness and final cable bundle diameter. No waterproof rating is claimed.',34,y,724,9)
    end()
    begin('Fasteners and small hardware / 3','Battery supports, optional mast and first-module fastener checks')
    table([['Specification','Qty','Allocation / fitting note']]+[list(x) for x in FASTENERS[16:]],[230,42,452],size=10)
    para('Rim bolts are provisional: compare the delivered 64 mm pattern, hole diameter, web thickness and supplied fasteners before ordering replacements. Use manufacturer-specified rim fastener strength and tightening procedure. Never separate rim halves while the tire is inflated. Confirm tube valve access and prevent tube pinching at the joint.',34,200,724,10)
    end()
    begin('Cutting and lathe work','Keep the 1/2 in shaft hex profile intact. P13 is turned and drilled; the purchased hex clamp hub avoids broaching.')
    rows=[['Part','Qty','Finished dimensions / operation','Tolerance / instruction'],
          ['EXM-3030',4,'650 mm side rails','Length +/-0.25; square ends within 0.1 across section'],
          ['EXM-3030',4,'400 mm end rails','Same; no tapped ends'],
          ['EXM-3030',4,'91 mm corner posts','Match all four within 0.10'],
          ['EXM-3060',2,'400 mm arm crossmembers','60 mm dimension vertical'],
          ['L01 hex axle',4,'1/2 in AF steel, L114.00; face both ends; axial M6 x 1 both ends, 10 full threads minimum, drill 14 deep','L +/-0.05; chamfer 0.3 x 45; hold hex in collet / soft jaws. Fit stock to purchased bearings before cutting batch.'],
          ['L02 pan spacer',8,'6061: OD12, bore6.6, L32.00','L +/-0.05; end squareness 0.05'],
          ['L03 bearing cage spacer',16,'6061: OD16, bore6.6, L44.00','L +/-0.02; match each set of four within 0.02'],
          ['L04 wheel spacer',4,'6061: OD17, bore 15.0, nominal L26.40','HOLD finish length until wheel and bearing stack measured; use 0.1 mm shims. OD must touch inner race only.'],
          ['L06 tray spacer',8,'6061: OD8, bore4.5, L6.00','L +/-0.10; allows strap to pass under tray'],
          ['L05 end washer',8,'Steel preferred: OD17, bore6.6, t2.0','Face / deburr; no contact with bearing shield or outer race'],
          ['P13 rim adapter',4,'OD90 flange 6 + pilot 39.90 x3, central bore15; four M4 counterbores','See dedicated section and P13 face sheet. Finish pilot and 64-BCD rim holes after measuring one rim.'],
          ['B05 sprocket modification',4,'Bore purchased 14 mm hole to 15.00 +0.10/-0.00','Preserve 16 x 16 M4 hole pattern, teeth and axial bosses. Use soft jaws, not teeth, for holding.']]
    y=table(rows,[100,33,305,286],size=8.5)
    para('Cut the chain into four closed loops of 54 pitches (432 mm pitch length, including the connecting link). Two 1 m chains are sufficient; third is spare. Set motor-to-axle center distance to approximately 167.923 mm with carriage slots, then adjust for the chain maker\'s running slack. Align sprocket planes with a straightedge before tightening.',34,y,724,9)
    end()
    begin('Lathe detail / shaft and turned spacers','Use the exact material and quantities from the stock list. Dimensions are final after the stated first-module hold points.')
    label('L01 / steel hex axle / quantity 4',38,513,13)
    c.setStrokeColor(navy);c.setFillColor(light);c.rect(70,407,351,38,fill=1,stroke=1)
    c.setDash(5,3);c.line(55,426,436,426);c.setDash()
    c.setLineWidth(1)
    for a,b in [(70,112),(379,421)]:
        c.line(a,418.5,b,418.5);c.line(a,433.5,b,433.5);c.line(b if a==70 else a,418.5,b if a==70 else a,433.5)
    dim(70,473,421,473,'114.00 +/-0.05')
    label('M6 x 1 both ends',70,381,10)
    label('10 mm full thread minimum; 14 mm drill depth',70,364,10)
    label('0.3 x 45 degree end chamfers',70,347,10)
    path=c.beginPath()
    for i in range(7):
        a=i*pi/3;xx=558+38*cos(a);yy=426+38*sin(a)
        if i==0:path.moveTo(xx,yy)
        else:path.lineTo(xx,yy)
    c.drawPath(path,stroke=1,fill=0);c.circle(558,426,15,stroke=1,fill=0)
    dim(607,393.1,607,458.9,'12.7 across flats')
    label('END VIEW',522,375,10)
    para('Retain the original 1/2 in hex flats. Face in a hex collet or protected soft jaws; center-drill on the shaft axis before tapping. Do not turn the bearing seats round. Deburr without rounding the hex corners along the bearing fit.',34,317,724,10)
    rows=[['Turned item','Qty','OD','Through bore','Length / thickness','Fit note'],
          ['L02 pan spacer',8,12,6.6,'32.00 +/-0.05','Square ends within 0.05'],
          ['L03 bearing cage spacer',16,16,6.6,'44.00 +/-0.02','Match each set of four within 0.02'],
          ['L04 rotating wheel spacer',4,17,15,'26.40 nominal','Finish to received stack; no contact with shield'],
          ['L05 retaining washer',8,17,6.6,'2.00 +/-0.05','Steel; turn OD18 stock to 17'],
          ['L06 battery tray spacer',8,8,4.5,'6.00 +/-0.10','Aluminum; permits strap underneath']]
    y=table(rows,[160,35,45,75,150,259],y=262,size=10)
    para('Leave 0.10-0.25 mm axle endplay after shimming. Verify free rotation after the end screws are tight. The 17 mm OD provides clearance inside the bearing inner-race OD (~18.06); check that spacers and washers never rub the shields. Ream spacer bores only if needed for clean running clearance.',34,y,724,9)
    end()
    begin('Axle assembly and shop sequence','All four drive units share the same parts. Left/right placement is mirrored; X wheel centers are +/-250 mm.')
    y=para('<b>Axial order, from chassis outward:</b> M6 end screw + OD17 washer; inner hex bearing in P01; 14T sprocket and clamping hex hub; outer hex bearing in P02; L04 inner-race spacer; hex wheel HyperHub; P13 adapter; shim allowance; OD17 washer + M6 end screw. The rim halves bolt to P13 independently of shaft retention. Retainer P10 captures each bearing flange independently of the rotating shaft. Set 0.10-0.25 mm axial endplay with shims; do not preload bearings by tightening the end screws. Do not clamp outer races through the axle stack.',34,520,724,10)
    y=table([['Y coordinate, left side','Feature'],['230 to 236','P01 structural side plate'],['229.65 to 237.600','Bearing nominal axial envelope; flange seats at Y236'],['249 nominal','Chain center plane; 10T boss points outward; align both sprockets here'],['244.6 to 253.4 / 253.4 to 273.4','14T central boss thickness 8.8 / hub thickness 20; rotate sprocket so its four unthreaded holes match hub threads'],['236 to 280','L03 cage spacer, length 44'],['280 to 286','P02 outer support; bearing flange at Y286'],['287.600 to 314 / 314 to 334','L04 length 26.40 / wheel hex HyperHub length 20'],['334 to 340 / 340 to 343','P13 flange 6 / pilot 3; rim web assumed 340 to 344, wheel center 342'],['229.65 to 343.65','L01 length 114; 0.65 space = nominal 0.50 shim + 0.15 endplay']],[220,504],y=y,size=9)
    para('<b>Build order:</b> (1) Cut and square rails; install T-nuts before closing corners. (2) Assemble lower/upper rectangles and posts; compare diagonals. (3) Fit P01 side plates and arm crossmembers. (4) Machine one P01/P02 bearing pair in an assembled spacer fixture. (5) Build one axle, check free rotation and retention, then finish L04. (6) Assemble motor carriage, 10T sprocket and chain; check slack through a full revolution. (7) Repeat remaining modules. (8) Install pan, padded battery trays, electronics subplates and covers. (9) Confirm arm screw engagement before mounting NERO. (10) Fit guards and perform unloaded low-speed tests.',34,y,724,10)
    end()
    begin('Module spaces and service access','X forward, Y left, Z up. Dimensions below describe reserved space, not a selected electronics enclosure.')
    if (OUT/'service_view.png').exists():c.drawImage(str(OUT/'service_view.png'),30,230,width=425,height=285,preserveAspectRatio=True,anchor='c')
    y=table([['Module','Reserved space, mm / location'],['Pi 5 + cooler / cables','150 x 150 x 80; center X=-230, Y=0, Z=210.48'],['Motor drivers','150 x 150 x 80; center X=230, Y=0, Z=210.48'],['Power conversion / protection','140 x 90 x 110; center X=0, Y=-155, Z=213.48'],['RTK receiver / expansion','140 x 90 x 110; center X=0, Y=155, Z=213.48'],['IMU','40 x 40 x 25; center X=0, Y=0, Z=280.48; rigid tray'],['Each battery','Body 169 x 48 x 42; padded tray 220 x 80; connector ends unobstructed']],[100,190],x=468,y=520,size=9)
    para('<b>Electrical interface:</b> the fixed packs are 4S (14.8 V nominal, 16.8 V full). Two in series reach 33.6 V full; do not connect that directly to a 24 V NERO/motor bus. Reserve a regulated 24 V branch, a Pi-compatible 5 V supply, per-pack protection, disconnect and fusing. Parallel packs require proper voltage matching and protection. Final converters and driver ratings remain unselected; current limits must protect the mechanical drive.',34,207,724,10)
    para('<b>RTK mast:</b> a removable 20 mm tube is shown as an optional hidden component. Leave it suppressed until the arm workspace is checked. A fixed tall mast near the arm can obstruct motion and satellite view. Sensor-specific holes, connectors, cable clamps and weatherproof enclosures are added when modules are selected.',34,123,724,10)
    end()
    begin('Engineering checks and release points','These calculations screen a prototype. They are not validated load, slope, impact or speed ratings.')
    y=table([['Check','Result','Meaning / remaining work'],['Bearing radial load','481 N vs 2220 N static catalog rating','30 kg total, quarter load/wheel, 3g, cantilever geometry. Axial scrub loads, housing flexure and fatigue not included.'],['Hex axle bending + torsion','82.9 MPa; assumed yield margin 3.02','Inscribed 12.7 mm round-shaft approximation, 12 Nm torque, 3g radial case. No notch or fatigue factor. Verify material certificate.'],['Straight travel example','1.84 Nm per wheel','30 kg, 5 degree slope, rolling coefficient 0.08, acceleration 0.3 m/s^2. Turning resistance is not included.'],['Stationary tipping screen','1.94 front; 3.68 side','20 kg centered base assumed, entire 7.8 kg arm + payload at 580 mm. Actual mass/CG, slopes, motion and grasp forces must be measured.'],['Chain alignment / length','54 pitches; C = 167.923 mm','Calculation passes; manufactured center, slack and hub plane must be checked on first module.'],['Axle fit and motor mounting','Supplier dimensions + rim fit hold','Fit P13 pilot, rim bolt holes, L04 spacer and hex hub on first module. Proof-test hub/adapter joint before arm operation.'],['NERO mounting','70 x 70 M5 pattern is a hold point','Published manual replica supports pattern; confirm delivered arm revision, thread depth and approved bolt engagement.']],[155,155,414],size=10)
    para('<b>Before arm operation:</b> weigh the assembled base and measure its CG; verify four-wheel ground contact; check arm reach and collisions using the actual gripper and payload; test static stability with a restrained load; test motor temperatures and skid-steer current on pavement and grass. The current design has no parking brake or suspension. Use restrained stationary tests and add braking if the operating case needs it.',34,y,724,10)
    end()
    begin('P13 / turned section and wheel interface','Quantity 4 | 6061-T6 | flange OD90 x6 + integral pilot OD39.90 x3 | all dimensions mm')
    # Axial section with a through bore; horizontal is the wheel axis.
    c.setStrokeColor(navy);c.setFillColor(light)
    c.rect(110,280,60,180,fill=1,stroke=1);c.rect(170,330.1,30,79.8,fill=1,stroke=1)
    c.setFillColor(white);c.rect(109,355,92,30,fill=1,stroke=0)
    c.setDash(5,3);c.line(80,370,235,370);c.setDash()
    dim(110,495,170,495,'6.00 +/-0.05');dim(170,470,200,470,'3.00 nominal / HOLD')
    dim(76,280,76,460,'OD90 +/-0.10')
    para('<b>Section A-A, schematic</b><br/>Left face meets the 20 mm hex HyperHub. Right shoulder locates the rim inboard web face. Central bore 15.0 through all9 mm; pilot 39.90 nominal. Axle remains hex and passes through the clearance bore.',265,510,480,11)
    para('<b>Lathe sequence:</b> saw four ~95 x95 x10 blanks. Grip with protected jaws; face, turn OD90 and bore15 in one setup. Reverse on protected bored jaws; face total thickness 9, then turn shoulder to flange 6 leaving pilot 3. Keep shoulder face runout within 0.05 to bore. Drill the two bolt patterns on the mill using the P13 face drawing.',265,410,480,10)
    para('<b>Receive-part hold:</b> catalog confirms center hole 40 and four holes on 64 BCD. The web thickness, bolt-hole diameter and dish profile are not published. Measure those before finishing the pilot or drilling R holes. Target 0.05-0.15 diametral pilot clearance; pilot must not bottom. CAD assumes 4 mm total web, a 3 mm pilot and M8 clearance holes. Revise P13 and hardware if measured parts differ; do not modify rim bolt holes without manufacturer acceptance.',265,297,480,10)
    para('<b>Assembly:</b> M4 x12 screws sit in OD7.5 x4.3-deep counterbores from the pilot end, leaving 4.7 mm grip and 7.3 mm nominal hub engagement. This recess clears the axle washer; verify at least 0.3 mm head-to-shim clearance. Spotface carefully where counterbores nearly meet the central bore. M8 x25 rim hardware is provisional for 6 mm flange + 4 mm web + two 1.6 mm washers + locknut. Confirm thread engagement and rim tightening instructions. Four M4 bolts see about 265 N each from 12 Nm torque alone; this excludes bending, preload, fatigue and bolt prying. The bought hub has no verified cantilever rating for this wheel. Test one restrained module under radial load and reversing torque before releasing the other three.',34,167,724,10)
    end()
    # Detailed part sheets. Hole coordinates are not rounded to pixel positions.
    for code,d in defs.items():
        thickness='6 flange / 9 overall' if code=='P13' else f'{d["t"]:g}'
        begin(f'{code} / {d["title"]}',f'Quantity {d["qty"]} | {d["material"]} | thickness {thickness} | datum: lower-left face | do not scale PDF')
        x0,y0=65,213;scale=min(385/d['w'],268/d['h'])
        w,h=d['w']*scale,d['h']*scale
        c.setFillColor(light);c.setStrokeColor(navy);c.setLineWidth(.9)
        if d.get('circular'):c.circle(x0+w/2,y0+h/2,w/2,fill=1,stroke=1)
        else:c.rect(x0,y0,w,h,fill=1,stroke=1)
        if d.get('pilot_diameter'):
            c.setDash(4,3);c.setStrokeColor(orange);c.circle(x0+w/2,y0+h/2,d['pilot_diameter']*scale/2,fill=0,stroke=1);c.setDash()
        for ho in d['holes']:
            if code=='P13' and ho['label']=='H':
                c.setStrokeColor(orange);c.circle(x0+ho['u']*scale,y0+ho['v']*scale,3.75*scale,fill=0,stroke=1)
            col=orange if ho['label']=='N' else teal
            c.setStrokeColor(col);c.setFillColor(white);xx=x0+ho['u']*scale;yy=y0+ho['v']*scale
            c.circle(xx,yy,ho['d']*scale/2,fill=1,stroke=1)
            c.setFont('Helvetica',6);c.setFillColor(col);c.drawString(xx+2,yy+3,ho['label'])
        for s in d['slots']:
            c.setStrokeColor(teal);c.setFillColor(white)
            c.roundRect(x0+(s['u']-s['length']/2)*scale,y0+(s['v']-s['width']/2)*scale,s['length']*scale,s['width']*scale,s['width']/2*scale,fill=1,stroke=1)
        for win in d['windows']:
            c.setStrokeColor(teal);c.setFillColor(white);c.rect(x0+(win['u']-win['w']/2)*scale,y0+(win['v']-win['h']/2)*scale,win['w']*scale,win['h']*scale,fill=1,stroke=1)
        c.setStrokeColor(navy);c.setFillColor(navy);c.setFont('Helvetica',10)
        c.line(x0,y0-20,x0+w,y0-20);c.line(x0,y0-24,x0,y0-14);c.line(x0+w,y0-24,x0+w,y0-14)
        c.drawCentredString(x0+w/2,y0-35,f'{d["w"]:g}')
        c.line(x0-20,y0,x0-20,y0+h);c.drawString(x0-42,y0+h/2,f'{d["h"]:g}')
        c.drawString(x0,y0-54,'(0,0) datum - U right, V up')
        # Group same hole types to keep coordinates readable without a tiny grid.
        groups=defaultdict(list)
        for ho in d['holes']:groups[(ho['label'],ho['d'],ho['process'])].append((ho['u'],ho['v']))
        y=521
        for (label,dia,process),points in groups.items():
            coords='; '.join(f'({u:g},{v:g})' for u,v in points)
            y=para(f'<b>{label}: {len(points)} x diameter {dia:g}</b><br/>{escape(process)}<br/>U,V: {coords}',482,y,276,8.5)
        if d['slots']:
            groups2=defaultdict(list)
            for s in d['slots']:groups2[(s['length'],s['width'],s['label'])].append((s['u'],s['v']))
            for (length,width,label),points in groups2.items():
                y=para(f'<b>{label}: {len(points)} slots {length:g} overall x {width:g}</b><br/>Horizontal; center U,V: '+ '; '.join(f'({u:g},{v:g})' for u,v in points),482,y,276,8.5)
        for win in d['windows']:y=para(f'<b>W: window {win["w"]:g} x {win["h"]:g}</b>; center ({win["u"]:g}, {win["v"]:g}). Internal R3 maximum permitted.',482,y,276,8.5)
        if y<65:raise ValueError(f'Drawing annotations overflow: {code}, {y}')
        y2=para('<b>Manufacturing:</b> '+escape(d['notes']),34,139,420,9)
        para('General: profile +/-0.25; non-fit hole location +/-0.10; deburr 0.2-0.5; break all sharp edges. Bearing-seat coaxiality target 0.05 after fixture boring. DXF layers: CUT, MACHINE, HOLD_ARM, HOLD_RIM, TURN, COUNTERBORE. Finish bores after rough cutting; no kerf included.',34,y2,420,8)
        end()
    begin('Guard strips, sourcing and handoff','Supplementary parts and source trail. No orders or supplier messages were sent.')
    y=table([['Item','Qty','Fabrication'],['Chain-guard top/bottom strips',4,'650 x 57 x 2 mm 5052; attach to P11/P01 using small angle clips and M4 screws. Match-drill clip holes after first dry assembly.'],['Chain-guard end strips',4,'57 x 214 x 2 mm 5052; attach with M4 screws and aluminum angle clips. Deburr edges.'],['Guard clip stock',1,'6061 angle 15 x 15 x 2 mm, 1 m; cut 20 x 25 mm clips; drill two 4.5 holes per clip, centered 7.5 from edge.'],['Battery end stops',4,'Soft polyurethane blocks 5 x 58 x 12; bond to tray at X +/-92 and pad battery-facing side. No exposed screw head near cells.'],['Optional printed parts','as needed','Cable combs, edge spacers and label holders only. Do not print wheel hubs, axles, arm mount or bearing supports.']],[170,40,514],size=9)
    keys=['rimdrawing','tirecatalog','nero','nerocad','manual','battery','pi','frame30','frame60','metal','hardware']
    for key in keys:
        y=para(f'<b>{key}:</b> <link href="{SOURCES[key]}" color="#127b86">{escape(SOURCES[key])}</link>',34,y,724,8)
    para('Native F3D contains original AgileX meshes in a posed assembly plus editable direct solids. STEP exports visible solids; it omits mesh geometry, hidden reserves and the optional mast. P13 DXF is a face layout, not its turned section. DXFs are nominal blank profiles; they are not CAM programs. The machine shop must review tolerances and hold points before making the full set.',34,y,724,9)
    end();c.save()
    data=dict(date=DATE,sources=SOURCES,bom=[dict(id=a,qty=b,part=c,description=d,unit_usd=e,source=f,note=g) for a,b,c,d,e,f,g in BOM],stock=STOCK,fasteners=FASTENERS,mechanical_target_usd=sum(x[1]*x[4] for x in BOM)+1095,motor_cost_excluded_usd=239.96)
    (OUT/'procurement.json').write_text(json.dumps(data,indent=2)+'\n')
    # Human-readable purchasing record stays in existing repository documentation.
    md=['# Revision 03 - detailed UGV design','',f'Updated {DATE}. See results/detailed_v3/NERO_UGV_build_packet.pdf for the shop drawings and complete assembly instructions.','',
        'This approved 10-inch revision supersedes Rev02; the previous CAD/packet and source snapshot remain in results/detailed_v2. University mill, lathe, saw and drill press are available. Motors are selected with user authorization; their cost stays outside the $1,000-$2,000 mechanical budget.','',
        '## Refined design request','',
        'Implement the recommended 10-inch pneumatic wheels on the existing NERO UGV and develop it into a detailed, practical prototype for pavement and short grass. Keep NERO, two fixed Zeee packs and Pi 5; select compatible motors and finalize the mechanical drive. Include real mounting features, shaft supports, retention, service access and module spaces. Provide exact purchased-part selections, quantities, checked prices, material orders, cutting lists, lathe operations and dimensioned plate drawings. Separate manufacturer dimensions from assumptions and identify what must be checked before batch fabrication.','',
        '## What to buy','', '| ID | Qty | Exact part / selection | Unit USD | Status |','|---|---:|---|---:|---|']
    for code,qty,part,desc,price,key,note in BOM:md.append(f'| {code} | {qty} | [{part}]({SOURCES[key]}) - {desc} | {price:.2f} | {note} |')
    md+=['', 'The PDF file guide on pages 2-5 explains each deliverable and how to use it. The Fusion working copy is UGV_chasis / NERO UGV - Rev03 - 10 inch; local snapshots are in results/detailed_v3. Cloud saves and local exports do not automatically synchronize.', '',f'Planning target **${data["mechanical_target_usd"]:.2f}**, mechanical only, including estimated stock, small hardware, shipping/tax and contingency. Expected range $1,500-$2,000 with university labor available; external machining is unquoted. **4 x [Saturn 5303-2402-0139]('+SOURCES['motor']+') at $59.99 = $239.96 excluded.** Catalog availability and shipment date must be rechecked at order time.','',
         '## What to cut and machine','', '| Stock | Qty | Specification | Allocation |','|---|---|---|---|']
    md+=['| '+' | '.join(x)+' |' for x in STOCK]
    md+=['', 'Lathe: four L114 mm hex axles with M6 end threads; eight OD12 x ID6.6 x L32 spacers; sixteen OD16 x ID6.6 x L44 matched bearing-cage spacers; four OD17 x ID15 x nominal L26.40 wheel spacers fitted to actual stack; eight OD17 x ID6.6 x t2 steel axle washers; eight OD8 x ID4.5 x L6 battery tray spacers. Mill/lathe the four purchased 14T sprocket bores to 15 mm to clear the hex corners. Preserve their bolt patterns. Turn four P13 rim adapters from 10 mm 6061-T6 plate: OD90 flange 6 + OD39.90 pilot 3, bore15; drill 16-square M4, counterbore7.5 x4.3 from pilot end, and provisional 64-BCD rim holes after measuring one rim.', '',
         'Plate work: P01-P13 profiles are in results/detailed_v3/dxf/. Bore bearing seats, tap marked holes, mill motor-carriage slots, and counterbore the NERO screws only after checking its actual interface. Finish axle/spacer lengths after dry-fitting the first module. Keep imperial and metric thicknesses distinct.','',
         '## What changed','',
         '- 650 x 460 bolted frame; 30 x 60 vertical arm crossmembers and a 10 mm bridge.',
         '- Four Azusa 7072 turf tires, OD254 x width76.2, with 7128 tubes and AZ1030 split steel rims. Custom P13 adapters mate to purchased hex HyperHubs. Rim web, pilot and hole size are first-part holds.',
         '- Four 24 V motors, 10:14 reduction, 54-pitch 05B chains, eight flanged bearings and four steel hex axles.',
         '- Structural side plates, removable chain guards, separate motor carriages, flanged-bearing retainers and end-screw axle retention.',
         '- Low padded battery trays, straps, Pi mounting pattern, rigid IMU supports and removable electronics plates.',
         '- Original AgileX NERO collision meshes transformed using the OEM URDF replace the illustrative arm.',
         '- Minimum represented rigid ground clearance is 90.48 mm at guard bottoms; belly pan is at 120.48 mm. Actual loaded clearance depends on tires.',
         '- Overall tire envelope 754 x 760.2 mm, 684 mm wheel track, 500 mm wheelbase; arm mount 316.48 mm high. Optional RTK mast stays hidden pending arm-sweep review.','',
         '## Check status and limits','',
         'Analytical checks pass for chain length, selected fit clearances and a first-order bearing/axle load case. These do not establish a rated payload, speed or slope. The 30 kg / 3g / 12 Nm axle case gives about 481 N outer-bearing load and 82.9 MPa equivalent stress for an inscribed round-shaft approximation. Material strength is assumed. No fatigue, full interference, fastener-joint, housing-flexure or dynamic stability validation has been performed.', '',
         'With a hypothetical 20 kg centered base and the entire arm plus 3 kg load placed at 580 mm, level-ground static moment ratios are 1.94 fore/aft and 3.68 sideways. Weigh the actual machine and measure CG before arm tests. No parking brake or suspension is provided.', '',
         'NERO: verify delivered revision, 70 x 70 M5 base pattern, thread depth and 7 mm nominal engagement before releasing P03. Axle hub width, bearing stack, motor boss clearance, chain plane and screw lengths must be checked on the first module. The model is detailed direct geometry, not a fully constrained kinematic assembly. Purchased wheel, motor, bearing and extrusion geometry is representative; do not calculate total mass from it.', '',
         'Saturn motors have an intermittent-duty limit at rated torque. Select current-limited drivers and test temperatures. Fixed packs are 14.8 V nominal / 16.8 V full each; series reaches 33.6 V full. Reserve regulated 24 V for NERO/motors and a suitable Pi supply; do not wire raw series packs to the 24 V bus. Electronics remain reserved, not finalized.', '',
         '## Files and regeneration','',
         '- UGVConcept/UGVConcept.py remains the registered Fusion entry. Its run() now loads detailed.py; run_concept_v1() preserves the original implementation.',
         '- UGVConcept/detailed.py: dimensions, named solids, OEM mesh pose, DXFs and analytical checks. Run with Python 3 before running in Fusion.',
         '- UGVConcept/fabrication.py: reportlab-based purchasing/shop packet. Run with bundled Python (reportlab installed) after Fusion captures views.',
         '- references/: original OEM mesh, URDF, license, vendor STEP files and datasheets. These are reference geometry; manufacturer pages are linked in the packet.',
         '- results/detailed_v3/: F3D, STEP, 13 DXFs, images, PDF and machine-readable check/procurement reports.',
         '- Original concept outputs remain in results/. No purchases or supplier communications were made.','']
    (ROOT/'README.md').write_text('\n'.join(md))
    print(f'Created {pdf} ({page} pages); mechanical target ${data["mechanical_target_usd"]:.2f}')


if __name__=='__main__':main()
