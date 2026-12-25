#!/usr/bin/env python3
import json, os, re, subprocess, sys, time, unicodedata, xml.etree.ElementTree as ET
from pathlib import Path

# ==============================================================================
# FALLBACK CONFIGURATION (Used when running without CLI arguments)
# ==============================================================================
DEFAULT_APK_PATH = Path("Objects/AeroCalculator.apk")
DEFAULT_API_LEVEL = "36"
FULL_VISUAL_AUDIT = os.environ.get("AEROCALC_FULL_VISUAL_AUDIT", "0") == "1"

APK = sys.argv[1] if len(sys.argv) > 1 else str(DEFAULT_APK_PATH)
API = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_API_LEVEL
PKG = 'flightdyn.aerocalculator'
OUT = Path(f'smoke-results/api-{API}/feature-regression')
OUT.mkdir(parents=True, exist_ok=True)
R = {'api': API, 'mode': 'full-visual' if FULL_VISUAL_AUDIT else 'quick', 'checks': []}

def run(*a,check=True,text=True):
 # Decode as UTF-8 explicitly: the Windows default codec cannot read some dumpsys output.
 p=subprocess.run(a,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=text,encoding='utf-8' if text else None,errors='replace' if text else None)
 if check and p.returncode: raise RuntimeError(f"{' '.join(a)}\n{p.stdout}\n{p.stderr}")
 return p.stdout.strip() if text else p.stdout

def adb(*a,check=True): return run('adb',*a,check=check)
def report(): (OUT/'report.json').write_text(json.dumps(R,indent=2),encoding='utf-8')
def rec(name,ok,detail=''):
 R['checks'].append({'name':name,'pass':bool(ok),'detail':detail}); report()
 if not ok: raise AssertionError(f'{name}: {detail}')
def bounds(s):
 m=re.fullmatch(r'\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]',s or '')
 return tuple(map(int,m.groups())) if m else None
def center(n):
 x1,y1,x2,y2=bounds(n.attrib['bounds']); return (x1+x2)//2,(y1+y2)//2
def norm(s): return re.sub(r'[^a-z0-9]+','',unicodedata.normalize('NFKD',s or '').lower())

DISPLAY_ALIASES = {
 'hp': {'hp','altitudehp'},
 'hg': {'hg','altitudehg'},
 'oat': {'oat','temperatureoat'},
 'tas': {'tas','airspeedtas'},
 'cas': {'cas','airspeedcas'},
 'eas': {'eas','airspeedeas'},
 'sref': {'sref','areasref'},
 'cref': {'cref','chordcref'},
 'clmax': {'clmax','flap0clmax','customclmax'},
 'nz': {'nz','nzpullup','nzturn'},
 'pressure': {'pressure','pressurep'},
 'temperature': {'temperature','temperatureoat','outsideairtemperatureoat'},
}

def equivalent_texts(t):
 q=norm(t)
 return DISPLAY_ALIASES.get(q,{q})
def dump(name):
 # Remove the previous dump first so a failed uiautomator call cannot return
 # an older screen. uiautomator also refuses while a fling is still animating.
 p=OUT/f'{name}.xml'
 for _ in range(6):
  p.unlink(missing_ok=True)
  adb('shell','rm','-f','/sdcard/window.xml',check=False)
  adb('shell','uiautomator','dump','/sdcard/window.xml',check=False); run('adb','pull','/sdcard/window.xml',str(p),check=False)
  if p.exists() and p.stat().st_size>0: return ET.parse(p).getroot()
  time.sleep(.7)
 raise AssertionError(f'uiautomator dump failed: {name}')
def shot(name, force=False):
 if not FULL_VISUAL_AUDIT and not force: return
 run('adb','exec-out','screencap','-p',text=False,check=False); time.sleep(.45)
 p=OUT/f'{name}.png'; p.parent.mkdir(parents=True,exist_ok=True)
 p.write_bytes(run('adb','exec-out','screencap','-p',text=False))
def display_size():
    size=adb('shell','wm','size')
    m=re.search(r'Override size: (\d+)x(\d+)',size) or re.search(r'Physical size: (\d+)x(\d+)',size)
    return tuple(map(int,m.groups()))

def density_scale():
    d=adb('shell','wm','density')
    m=re.search(r'Override density: (\d+)',d) or re.search(r'Physical density: (\d+)',d)
    return int(m.group(1))/160

def nodes(root): return [n for n in root.iter('node') if n.attrib.get('package')==PKG]
def allnodes(root): return list(root.iter('node'))
def texts(root,app_only=True):
 src=nodes(root) if app_only else allnodes(root)
 return [n.attrib.get('text','').strip() for n in src if n.attrib.get('text','').strip()]
def find(root,t,app_only=True):
 qs=equivalent_texts(t); src=nodes(root) if app_only else allnodes(root)
 return next((n for n in src if norm(n.attrib.get('text','')) in qs),None)
def find_contains(root,t,app_only=True):
 q=norm(t); src=nodes(root) if app_only else allnodes(root)
 return next((n for n in src if q and q in norm(n.attrib.get('text',''))),None)
def find_any(root,names,app_only=True):
 for name in names:
  n=find(root,name,app_only)
  if n is not None:return n
 return None
def parents(root): return {c:p for p in root.iter() for c in p}
def tap(n):
 x,y=center(n); adb('shell','input','tap',str(x),str(y)); time.sleep(.8)
def taptext(t,app_only=True):
 r=dump('tap-'+norm(t)); n=find(r,t,app_only); rec('visible:'+t,n is not None,str(texts(r,app_only)[:60])); tap(n)
def wait_text(t,prefix,timeout=8,app_only=True):
 end=time.time()+timeout; i=0; last=[]
 while time.time()<end:
  r=dump(f'{prefix}-{i}'); last=texts(r,app_only)
  n=find(r,t,app_only)
  if n is not None:return r,n
  time.sleep(.35); i+=1
 raise AssertionError(f'{t!r} not visible; last={last[:80]}')
def foreground(stage,expected=None):
 s=adb('shell','dumpsys','activity','activities',check=False); line=next((x.strip() for x in s.splitlines() if 'mResumedActivity' in x or 'topResumedActivity' in x),'')
 rec('foreground:'+stage,PKG in line,line); rec('alive:'+stage,bool(adb('shell','pidof',PKG,check=False)),line)
 if expected: rec('activity:'+stage,expected.lower() in line.lower(),line)
 l=adb('logcat','-d',check=False); (OUT/f'{stage}-logcat.txt').write_text(l,encoding='utf-8',errors='replace')
 rec('runtime:'+stage,re.search(rf'AndroidRuntime: Process: {re.escape(PKG)}|ANR in {re.escape(PKG)}|Process: {re.escape(PKG)}.*has died',l,re.I) is None,'runtime failure')
def scrollview(root): return next((n for n in nodes(root) if n.attrib.get('class')=='android.widget.ScrollView' and n.attrib.get('scrollable')=='true'),None)
def scroll(root,up=True,required=True):
 sv=scrollview(root)
 if sv is None:
  if required: rec('scrollview',False,'missing scrollable ScrollView')
  return False
 x1,y1,x2,y2=bounds(sv.attrib['bounds']); x=(x1+x2)//2; h=y2-y1; sy=y1+int(h*(.82 if up else .28)); ey=y1+int(h*(.28 if up else .82))
 adb('shell','input','swipe',str(x),str(sy),str(x),str(ey),'420'); time.sleep(.6); return True
def until(names,prefix,n=12):
 seen=[]
 for i in range(n+1):
  r=dump(f'{prefix}-{i}'); ts=texts(r); seen += [x for x in ts if x not in seen]
  for name in names:
   q=find(r,name)
   if q is not None:return r,q,seen
  if i<n: scroll(r,True)
 raise AssertionError(f'{names} not reachable; seen={seen}')
def top():
 for i in range(12):
  r=dump(f'top-{i}')
  if find(r,'Airplane') is not None:return r
  scroll(r,False)
 return dump('top-final')
def layout(root,name):
 ns=nodes(root); rec('app-tree:'+name,bool(ns),'empty')
 rb=bounds(ns[0].attrib.get('bounds','')); rec('root-bounds:'+name,rb is not None,str(rb)); x1,_,x2,_=rb; bad=[]
 for n in ns:
  z=bounds(n.attrib.get('bounds',''))
  if not z or z[2] <= z[0] or z[3] <= z[1]: continue
  if z[0] < x1-1 or z[2] > x2+1: bad.append((n.attrib.get('text'),z))
 rec('horizontal-overflow:'+name,not bad,str(bad[:8]))
def row_unit_node(root,label):
 # The unit control is the right-most clickable node in the label's row.
 pm=parents(root); lab=find(root,label)
 if lab is None:return None
 p=pm.get(lab)
 for _ in range(4):
  if p is None:break
  cand=[]
  for x in p.iter('node'):
   b=bounds(x.attrib.get('bounds',''))
   if b and b[2]>b[0] and b[3]>b[1] and x.attrib.get('clickable')=='true': cand.append((b[0],x))
  if len(cand)>=2: return max(cand,key=lambda z:z[0])[1]
  p=pm.get(p)
 return None

def row_edit_node(root,label):
 pm=parents(root); lab=find(root,label)
 if lab is None:return None
 p=pm.get(lab)
 for _ in range(4):
  if p is None:break
  e=next((x for x in p.iter('node') if x.attrib.get('class')=='android.widget.EditText'),None)
  if e is not None:return e
  p=pm.get(p)
 return None

def edit(label,value):
 top()
 for i in range(10):
  r=dump(f'edit-{norm(label)}-{i}'); pm=parents(r); lab=find(r,label)
  if lab is not None:
   p=pm.get(lab); e=next((x for x in p.iter('node') if x.attrib.get('class')=='android.widget.EditText'),None) if p is not None else None
   if e is not None:
    tap(e); time.sleep(.35); adb('shell','input','keyevent','123',check=False)
    for _ in range(18): adb('shell','input','keyevent','67',check=False)
    adb('shell','input','text',str(value)); time.sleep(.3)
    ime=adb('shell','dumpsys','input_method')
    if 'mInputShown=true' in ime or 'isInputViewShown=true' in ime: adb('shell','input','keyevent','4',check=False)
    time.sleep(.4); return
  scroll(r,True)
 raise AssertionError('edit not found '+label)
def result(label):
 for i in range(18):
  r=dump(f'result-{norm(label)}-{i}'); pm=parents(r); n=find(r,label)
  if n is not None:
   p=pm.get(n); vals=[x.attrib.get('text','').strip() for x in p.iter('node') if x is not n and x.attrib.get('text','').strip()]
   if vals:return vals[0]
  scroll(r,True)
 raise AssertionError('output missing '+label)
def num(s):
 m=re.search(r'[-+]?\d+(?:[.,]\d+)?',s.replace(' ','')); return float(m.group(0).replace(',','.')) if m else float('nan')
def header_icon(which):
 r=dump('icon-'+which); imgs=[]
 for n in nodes(r):
  if n.attrib.get('class')!='android.widget.ImageView': continue
  z=bounds(n.attrib.get('bounds',''))
  if z and z[1] < 420: imgs.append((center(n)[0],n))
 imgs.sort(key=lambda p:p[0],reverse=True)
 idx=0 if which=='menu' else 1
 rec('header-icon:'+which,len(imgs)>idx,str([(x,n.attrib.get('bounds')) for x,n in imgs]))
 tap(imgs[idx][1])
def open_menu(stage='menu'):
 header_icon('menu'); r,_=wait_text('Clear Inputs',stage)
 required=['Clear Inputs','Import Airplanes','Export Airplanes','Settings','Send Feedback','About']
 miss=[x for x in required if find(r,x) is None]
 rec('menu-items:'+stage,not miss,f'missing={miss}; visible={texts(r)}')
 shot(stage)
 return r
def select_menu(item,stage):
 r=open_menu(stage+'-menu'); n=find(r,item); rec('menu-select:'+item,n is not None,str(texts(r))); tap(n); time.sleep(.8)
def back(): adb('shell','input','keyevent','4',check=False); time.sleep(.8)
def return_to_main(stage):
 r,_=wait_text('AIRPLANES',stage)
 foreground(stage,'.main')
 return r

def choose_option(current_names, option, stage):
 r,n,_=until(current_names,stage+'-find',12)
 rec('selector-current:'+stage,n is not None,str(texts(r)[:80]))
 tap(n)
 d,o=wait_text(option,stage+'-sheet',timeout=8)
 rec('selector-option:'+stage,o is not None,str(texts(d)[:100]))
 tap(o); time.sleep(.45)
 state=dump(stage+'-state'); layout(state,stage); shot('input-audit/'+stage)
 return state

def audit_all_input_modes():
 if str(API) != '36': return
 profiles=[
  ('280dp','560x1120','320'),
  ('320dp','640x1280','320'),
  ('360dp','720x1280','320'),
  ('393dp','1080x2340','440'),
  ('411dp','1080x2400','420'),
 ]
 for label,size,density in profiles:
  adb('shell','wm','size',size); adb('shell','wm','density',density)
  adb('shell','cmd','window','user-rotation','lock','0',check=False)
  adb('shell','pm','clear',PKG,check=False); adb('logcat','-c',check=False)
  adb('shell','monkey','-p',PKG,'-c','android.intent.category.LAUNCHER','1'); time.sleep(2.2)
  foreground('audit-'+label,'.main')
  wait_text('INPUTS','audit-'+label+'-ready')
  shot('input-audit/'+label+'-baseline')

  # Altitude: exercise all computational modes; verify hardware/GPS choices are present.
  r=dump('audit-'+label+'-alt-start'); cur=['HP','Altitude HP']
  tap(find_any(r,cur)); d,_=wait_text('Pressure Altitude','audit-'+label+'-alt-sheet')
  for option in ['Geometric Altitude','Altitude from GPS','Pressure','Pressure from Sensor']:
   if find(d,option) is None:
    try: d,_,_=until([option],'audit-'+label+'-alt-option-'+norm(option),8)
    except Exception: pass
   rec('alt-option-present:'+label+':'+option,find(d,option) is not None,str(texts(d)[:100]))
  tap(find(d,'Pressure Altitude')); time.sleep(.3)
  choose_option(['HP','Altitude HP'],'Geometric Altitude',label+'-alt-geometric'); cur=['HG','Altitude HG']
  choose_option(cur,'Pressure',label+'-alt-pressure'); cur=['P','Static Pressure','Pressure']
  choose_option(cur,'Pressure Altitude',label+'-alt-pressure-altitude')

  # Temperature: computational modes plus sensor option discoverability.
  choose_option(['OAT','Temperature OAT'],'Δ ISA',label+'-temp-delta-isa')
  r=dump('audit-'+label+'-temp-delta'); n=find_any(r,['Δ ISA']); tap(n)
  d,_=wait_text('Outside Air Temperature','audit-'+label+'-temp-sheet')
  rec('temp-sensor-present:'+label,find(d,'Temperature from Sensor') is not None,str(texts(d)[:80]))
  tap(find(d,'Outside Air Temperature')); time.sleep(.3); shot('input-audit/'+label+'-temp-oat')

  # Speed: every non-hardware mode; GPS mode must be present in the picker.
  speed_states=[
   (['CAS','Airspeed CAS'],'TAS',['TAS','Airspeed TAS'],'tas'),
   (['TAS','Airspeed TAS'],'CAS',['CAS','Airspeed CAS'],'cas'),
   (['CAS','Airspeed CAS'],'EAS',['EAS','Airspeed EAS'],'eas'),
   (['EAS','Airspeed EAS'],'Mach',['Mach'],'mach'),
   (['Mach'],'Lift Coefficient',['CL','Lift Coefficient'],'cl'),
   (['CL','Lift Coefficient'],'Stall-Speed Factor',['VS Factor','VS Fact'],'vs-factor'),
   (['VS Factor','VS Fact'],'Ground Speed',['Ground Speed','Grnd Speed'],'ground-speed'),
   (['Ground Speed','Grnd Speed'],'Dynamic Pressure',['Dynamic Pressure','q'],'dynamic-pressure'),
   (['Dynamic Pressure','q'],'Impact Pressure',['Impact Pressure','qc'],'impact-pressure'),
  ]
  for current,opt,next_names,slug in speed_states:
   choose_option(current,opt,label+'-spd-'+slug)
  r,spdbtn,_=until(['Impact Pressure','qc'],'audit-'+label+'-spd-gps-check',12); tap(spdbtn)
  d,_,_=until(['Ground Speed from GPS'],'audit-'+label+'-spd-gps-option',10)
  rec('gps-speed-option-present:'+label,find(d,'Ground Speed from GPS') is not None,str(texts(d)[:120]))
  cancel=find(d,'Cancel'); tap(cancel) if cancel is not None else back(); time.sleep(.3)

  # Maneuver / angular modes.
  choose_option(['NZ (Pull-up)','NZ','N Z (Pull-up)'],'Normal Load Factor (Wind-up Turn)',label+'-nz-turn')
  choose_option(['NZ (Turn)','NZ'],'Bank Angle (Wind-up Turn)',label+'-nz-bank')
  choose_option(['Bank Angle','Bank'],'Normal Load Factor (Pull-up)',label+'-nz-pullup')
  choose_option(['Track Angle','Track'],'Heading Angle',label+'-angle-heading')
  choose_option(['Heading Angle','Heading'],'Track Angle (Course)',label+'-angle-track')
  choose_option(['Sideslip Angle','Sideslip'],'Drift Angle',label+'-lateral-drift')
  choose_option(['Drift Angle','Drift'],'Sideslip Angle β',label+'-lateral-sideslip')

  # Wind representation modes.
  choose_option(['Headwind','HeadWind','HeadWnd'],'Wind Speed / Wind Direction',label+'-wind-vector')
  choose_option(['Wind Speed','Wind Spd','WindSpd'],'Headwind / Crosswind',label+'-wind-components')
  foreground('audit-finish-'+label,'.main')

def restored_airplane_weight_survives_restart():
 # Regression: a saved airplane with a profile weight (MTOW) used to crash
 # Activity_Resume on every launch, so the app only reopened after clearing data.
 ext=f'/sdcard/Android/data/{PKG}/files'
 profile=OUT/'restart-airplanes.txt'; tags=OUT/'restart-taglist.txt'
 profile.write_text('N=1\n1_Name=Restart Jet\n1_S=16\n1_c=1.5\n1_Sunit=0\n1_cunit=0\n1_Wunit=0\n1_W1=1000\n1_F0=1.5\n',encoding='utf-8')
 tags.write_text('1\n',encoding='utf-8')
 adb('shell','am','force-stop',PKG); adb('shell','mkdir','-p',ext,check=False)
 adb('push',str(profile),ext+'/airplanes.txt'); adb('push',str(tags),ext+'/taglist.txt')
 adb('logcat','-c',check=False); adb('shell','monkey','-p',PKG,'-c','android.intent.category.LAUNCHER','1'); time.sleep(2.5)
 foreground('restart-profile-launch','.main'); taptext('INPUTS'); time.sleep(.4)
 top(); r=dump('restart-picker-entry'); tap(find(r,'Custom Airplane'))
 d,n=wait_text('Restart Jet','restart-picker'); tap(n); time.sleep(.5)
 # Selecting a profile starts from its first stored weight and flap.
 r,w,_=until(['MTOW'],'restart-weight-entry',12)
 rec('profile-auto-weight',w is not None,str(texts(r)[:60]))
 rec('profile-auto-flap',any('F0' in t.replace(' ','') or 'Flap0' in t.replace(' ','') for t in texts(r)),str(texts(r)[:60]))
 adb('shell','input','keyevent','3'); time.sleep(1.2)
 adb('shell','am','force-stop',PKG); adb('logcat','-c',check=False)
 adb('shell','monkey','-p',PKG,'-c','android.intent.category.LAUNCHER','1'); time.sleep(2.5)
 foreground('restart-profile-relaunch','.main'); top(); r=dump('restart-profile-restored')
 rec('restart-profile-airplane-restored',find(r,'Restart Jet') is not None,str(texts(r)[:40]))
 r,w,_=until(['MTOW'],'restart-profile-weight',12)
 rec('restart-profile-weight-restored',w is not None,str(texts(r)[:60]))

def main():
 adb('install','-r',APK); adb('shell','wm','size','1080x2340'); adb('shell','wm','density','440'); adb('shell','cmd','window','user-rotation','lock','0',check=False); adb('shell','pm','clear',PKG,check=False); adb('logcat','-c',check=False)
 adb('shell','monkey','-p',PKG,'-c','android.intent.category.LAUNCHER','1'); time.sleep(3); foreground('launch','.main')
 r=dump('inputs-top'); layout(r,'inputs-top'); shot('inputs-top')
 for t in ['AIRPLANES','INPUTS','CALCULATE','HP','OAT','CAS']: rec('input:'+t,find(r,t) is not None,str(texts(r)[:50]))
 rb,_,seen=until(['Headwind','HeadWind','HeadWnd','WindSpd','Wind Spd','Wind Speed'],'inputs-bottom'); rec('inputs-bottom',True,str(seen[-20:])); layout(rb,'inputs-bottom'); shot('inputs-bottom')


 # Incomplete numeric editing must not crash backgrounding or restored startup.
 for partial in ['.', '-']:
  edit('OAT',partial)
  adb('shell','input','keyevent','3'); time.sleep(.5)
  adb('shell','monkey','-p',PKG,'-c','android.intent.category.LAUNCHER','1'); time.sleep(.8)
  foreground('incomplete-number-'+norm(partial),'.main')
  r=dump('incomplete-number-restored'); rec('incomplete-number-reopens:'+partial,find(r,'OAT') is not None,str(texts(r)[:30]))

 top(); r=dump('airplane-picker-entry'); plane_btn=find(r,'Custom Airplane'); rec('airplane-picker-button',plane_btn is not None,str(texts(r)[:60])); tap(plane_btn); time.sleep(.5)
 ap,_=wait_text('Cancel','airplane-picker')
 rec('fresh-install-no-example-airplanes',find_contains(ap,'Boeing') is None and find_contains(ap,'Airbus') is None,str(texts(ap)[:100]))
 layout(ap,'airplane-picker'); shot('airplane-picker', force=True)
 custom=find(ap,'Custom Airplane'); tap(custom) if custom is not None else back(); time.sleep(.4)

 top(); r=dump('selector'); tap(find(r,'HP')); d,_=wait_text('Pressure Altitude','alt-dialog'); rec('alt-selector',find(d,'Geometric Altitude') is not None,str(texts(d))); shot('altitude-selector'); tap(find(d,'Pressure Altitude'))
 time.sleep(.5); r=dump('unit'); tap(find(r,'ft')); d,_=wait_text('km','unit-dialog'); rec('unit-selector',find(d,'m') is not None,str(texts(d))); shot('altitude-unit-selector'); tap(find(d,'ft')); time.sleep(.5)

 # Bottom sheets should behave like native sheets: a deliberate downward pull closes them.
 top(); r=dump('sheet-swipe-entry'); tap(find(r,'HP')); d,_=wait_text('Pressure Altitude','sheet-swipe-open')
 w,h=display_size(); adb('shell','input','swipe',str(w//2),str(int(h*.55)),str(w//2),str(int(h*.82)),'350'); time.sleep(.7)
 d=dump('sheet-swipe-dismissed'); rec('sheet-swipe-down-dismiss',find(d,'Altitude Type') is None,str(texts(d)[:80]))

 # Regression: with Android 15+ edge-to-edge the sheet was placed in Activity coordinates and
 # stopped above the content bottom, leaving the last input row visible and tappable below it.
 top(); r=dump('sheet-bottom-entry'); tap(find(r,'HP')); d,_=wait_text('Pressure Altitude','sheet-bottom-open')
 cancel=find(d,'Cancel'); pager=next((n for n in nodes(d) if n.attrib.get('class','').endswith('ViewPager')),None)
 gap=bounds(pager.attrib['bounds'])[3]-bounds(cancel.attrib['bounds'])[3] if cancel is not None and pager is not None else None
 rec('sheet-reaches-content-bottom',gap is not None and 0<=gap<=int(24*density_scale()),f'gap={gap}')
 back(); time.sleep(.4)

 # Inputs -> Calculate must work regardless of where the finger starts.
 top(); r=dump('input-swipe-entry')
 e=row_edit_node(r,'CAS')
 rec('input-swipe-edit-found',e is not None,str(texts(r)[:60]))
 if e is not None:
  x1,y1,x2,y2=bounds(e.attrib.get('bounds','')); sy=(y1+y2)//2
  adb('shell','input','swipe',str((x1+x2)//2),str(sy),str(int(w*.96)),str(sy),'350'); time.sleep(.8)
  d=dump('input-swipe-edit-calculate'); rec('input-swipe-edit-to-calculate',find_contains(d,'Pressure Altitude') is not None,str(texts(d)[:80]))
  taptext('INPUTS'); time.sleep(.4); top()

 r=dump('input-swipe-selector-entry'); selector=find(r,'CAS')
 rec('input-swipe-selector-found',selector is not None,str(texts(r)[:60]))
 if selector is not None:
  # Start within the selector and move right to the adjacent Calculate tab.
  x1,y1,x2,y2=bounds(selector.attrib.get('bounds','')); sy=(y1+y2)//2
  adb('shell','input','swipe',str(x2-12),str(sy),str(int(w*.96)),str(sy),'350'); time.sleep(.8)
  d=dump('input-swipe-selector-calculate'); rec('input-swipe-selector-to-calculate',find_contains(d,'Pressure Altitude') is not None,str(texts(d)[:80]))
  taptext('INPUTS'); time.sleep(.4); top()

 r=dump('input-swipe-unit-entry'); unit=row_unit_node(r,'CAS')
 rec('input-swipe-unit-found',unit is not None,str(texts(r)[:60]))
 if unit is not None:
  x1,y1,x2,y2=bounds(unit.attrib.get('bounds','')); sy=(y1+y2)//2
  adb('shell','input','swipe',str(x1+4),str(sy),str(int(w*.96)),str(sy),'350'); time.sleep(.8)
  d=dump('input-swipe-unit-calculate'); rec('input-swipe-unit-to-calculate',find_contains(d,'Pressure Altitude') is not None,str(texts(d)[:80]))
  taptext('INPUTS'); time.sleep(.4); top()

 # Results must return to Inputs when the swipe starts on a value.
 taptext('CALCULATE'); time.sleep(.8)
 for zone, start, end in [('value', .72, .12), ('label', .32, .08)]:
  r=dump('results-swipe-'+zone+'-entry')
  output=find_contains(r,'Pressure Altitude')
  rec('results-swipe-'+zone+'-found',output is not None,str(texts(r)[:60]))
  y1,y2=bounds(output.attrib['bounds'])[1::2]; sy=(y1+y2)//2
  adb('shell','input','swipe',str(int(w*start)),str(sy),str(int(w*end)),str(sy),'350'); time.sleep(.8)
  d=dump('results-swipe-'+zone+'-inputs')
  rec('results-swipe-'+zone+'-to-inputs',find(d,'CAS') is not None,str(texts(d)[:80]))
  taptext('CALCULATE'); time.sleep(.6)
 # A right swipe at the final page must stay on Results.
 r=dump('results-swipe-right-entry'); output=find_contains(r,'Pressure Altitude')
 y1,y2=bounds(output.attrib['bounds'])[1::2]; sy=(y1+y2)//2
 adb('shell','input','swipe',str(int(w*.12)),str(sy),str(int(w*.88)),str(sy),'350'); time.sleep(.8)
 d=dump('results-swipe-right-boundary')
 rec('results-swipe-right-stays-results',find_contains(d,'Pressure Altitude') is not None,str(texts(d)[:80]))
 taptext('INPUTS'); time.sleep(.5); top()

 # Start in the gap between the value and unit, outside Android system back-gesture edges.
 r=dump('input-swipe-margin-entry'); e=row_edit_node(r,'CAS')
 if e is not None:
  x1,y1,x2,y2=bounds(e.attrib.get('bounds','')); sy=(y1+y2)//2
  adb('shell','input','swipe',str(int(w*.785)),str(sy),str(int(w*.98)),str(sy),'350'); time.sleep(.8)
  d=dump('input-swipe-margin-calculate'); rec('input-swipe-margin-to-calculate',find_contains(d,'Pressure Altitude') is not None,str(texts(d)[:80]))
  taptext('INPUTS'); time.sleep(.4)

 for lab,val in [('HP','0'),('OAT','15'),('CAS','100'),('Weight','1000'),('SREF','16'),('cREF','1.5'),('CL,MAX','1.5'),('NZ (Pull-up)','1')]: edit(lab,val)
 top(); taptext('CALCULATE'); time.sleep(1); foreground('calculate','.main'); r=dump('outputs-top'); layout(r,'outputs-top'); shot('outputs-top')
 rec('recalculation-replaces-old-results',sum('Pressure Altitude' in n.attrib.get('text','') for n in nodes(r)) == 1,str(texts(r)[:60]))
 # The label carries a symbol (Pressure Altitude HP), so match by content and
 # require it: a silent skip would leave the output help untested.
 helper_label=find_contains(r,'Pressure Altitude')
 rec('output-helper-label',helper_label is not None,str(texts(r)[:60]))
 if helper_label is not None:
  tap(helper_label); time.sleep(.6); hd=dump('output-helper')
  # The unit heading exists only inside the help sheet, on every output.
  rec('output-helper-open',find(hd,'SI / REFERENCE UNIT') is not None,str(texts(hd)[:100]))
  shot('output-helper'); back(); time.sleep(.5)
  closed=dump('output-helper-back-dismissed'); rec('output-helper-back-dismisses',find(closed,'SI / REFERENCE UNIT') is None,str(texts(closed)[:30]))
 for lab,exp,tol in [('Pressure p',1013.25,1),('Temperature OAT',15,.2),('Density ρ',1.225,.03),('Calibrated Airspeed',100,.5)]:
  sv=result(lab); v=num(sv); rec('calc:'+lab,abs(v-exp)<=tol,f'{sv} expected {exp}±{tol}')
 r,_,seen=until(['AlongTrack Crosswind'],'outputs-bottom',18); rec('outputs-bottom',True,str(seen[-20:])); shot('outputs-bottom')

 taptext('INPUTS'); taptext('AIRPLANES'); foreground('airplanes','.main'); r=dump('airplanes'); layout(r,'airplanes'); shot('airplanes')
 header_icon('plus'); foreground('aircraft-editor','.airp'); r=dump('aircraft-editor'); rec('editor-open',all(find(r,x) is not None for x in ['Save','Cancel','Name']),str(texts(r)[:80])); layout(r,'editor'); shot('editor-top')
 if scrollview(r) is not None:
  before=tuple(texts(r)); scroll(r,True,required=False); r2=dump('editor-bottom'); rec('editor-scroll',tuple(texts(r2))!=before,str(texts(r2)[:80])); shot('editor-bottom')
 else:
  rec('editor-fits-without-scroll',True,str(texts(r)[:80]))
 # An unchanged editor closes without the discard prompt.
 c=find(dump('editor-close'),'Cancel'); tap(c) if c is not None else back(); time.sleep(.8)
 d=dump('editor-unchanged-close'); rec('editor-unchanged-no-prompt',find_contains(d,'discard changes') is None,str(texts(d,app_only=False)[:40]))
 return_to_main('editor-unchanged-return')
 # A changed editor asks before discarding.
 taptext('AIRPLANES'); header_icon('plus'); foreground('aircraft-editor-changed','.airp')
 r=dump('editor-changed'); e=next((n for n in nodes(r) if n.attrib.get('class')=='android.widget.EditText'),None)
 rec('editor-name-field',e is not None,str(texts(r)[:40])); tap(e); adb('shell','input','text','Draft'); time.sleep(.4)
 ime=adb('shell','dumpsys','input_method',check=False)
 if 'mInputShown=true' in ime or 'isInputViewShown=true' in ime: back()
 c=find(dump('editor-close'),'Cancel'); tap(c) if c is not None else back(); d,_=wait_text('Discard','editor-discard')
 rec('editor-discard-dialog',find_contains(d,'discard changes') is not None,str(texts(d))); shot('editor-discard-dialog'); tap(find(d,'Discard'))
 return_to_main('editor-discard-return')

 # Back on INPUTS asks for a second press instead of closing the app.
 taptext('INPUTS'); time.sleep(.4); back(); time.sleep(.6)
 foreground('inputs-single-back','.main')

 open_menu('main-menu'); back(); return_to_main('menu-close')

 select_menu('Clear Inputs','clear-inputs'); d,_=wait_text('Confirm','clear-dialog'); rec('clear-dialog',find(d,'Cancel') is not None and find_contains(d,'clear the inputs') is not None,str(texts(d))); shot('clear-inputs-dialog'); tap(find(d,'Cancel')); return_to_main('clear-cancel-return')

 select_menu('About','about'); d,_=wait_text('About','about-dialog'); rec('about-dialog',find_contains(d,'AeroCalculator') is not None,str(texts(d))); shot('about-dialog'); back(); return_to_main('about-return')

 select_menu('Send Feedback','feedback'); d,_=wait_text('Feedback and Bug Report','feedback-dialog'); rec('feedback-dialog',find_contains(d,'Choose the means') is not None,str(texts(d))); shot('feedback-dialog'); back(); return_to_main('feedback-return')

 select_menu('Settings','settings'); d,_=wait_text('Green Peace','settings-screen'); foreground('settings','.main'); rec('settings-items',find_contains(d,'Altitude Unit') is not None and find_contains(d,'Pressure Unit') is not None,str(texts(d)[:80])); layout(d,'settings'); shot('settings')
 theme_btn=find(d,'Green Peace')
 rec('settings-theme-button',theme_btn is not None,str(texts(d)[:80]))
 if theme_btn is not None:
  tap(theme_btn); td,_=wait_text('Ancient Brown','theme-sheet'); rec('theme-sheet',find(td,'Dark Shadows') is not None and find(td,'Orange Juice') is not None,str(texts(td)[:80])); layout(td,'theme-sheet'); shot('settings-theme-sheet'); cancel=find(td,'Cancel'); tap(cancel) if cancel is not None else back(); time.sleep(.5)
 back(); return_to_main('settings-return')

 select_menu('Export Airplanes','export'); d,_=wait_text('OK','export-explorer'); rec('export-explorer',find(d,'OK') is not None,str(texts(d)[:80])); layout(d,'export-explorer'); shot('export-explorer'); back(); return_to_main('export-return')

 select_menu('Import Airplanes','import'); time.sleep(1.2); d=dump('import-system-chooser'); rec('import-system-chooser',bool(texts(d,app_only=False)),str(texts(d,app_only=False)[:80])); shot('import-system-chooser'); back(); return_to_main('import-return')

 restored_airplane_weight_survives_restart()

 # Full visual/state sweep is intentionally opt-in; quick CI remains mechanical and compact.
 if FULL_VISUAL_AUDIT:
  audit_all_input_modes()

 report(); print(json.dumps(R,indent=2))

try: main()
except Exception as e:
 R['error']=f'{type(e).__name__}: {e}'; report()
 try: shot('failure', force=True)
 except Exception: pass
 raise
finally:
 adb('shell','wm','size','reset',check=False); adb('shell','wm','density','reset',check=False); adb('shell','cmd','window','user-rotation','free',check=False)
