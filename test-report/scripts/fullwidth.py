"""A4 print layout. Coordinates in points, measured down from the page top."""
from pathlib import Path
import json,math,re,statistics,unicodedata
from functools import lru_cache
from PIL import Image
import pymupdf as fitz
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor as _hex
import ui,results
from ui import tr,sep
def HexColor(color):return _hex(ui.colors.get(color,color))

PW,PH=595.28,841.89
L,T,B=56.7,49,793
W=PW-2*L
N,D,G,H,A,F='#1E3A5F','#1F2937','#6B7280','#EEF4FB','#F4F7FA','#D7E1EB'
BLUE='#31689F'
GOOD,BAD,WARN='#15803D','#B91C1C','#B45309'
WHITE='#FFFFFF'
tones={'blue':(N,H),'warning':(WARN,'#FFFBEB'),'final':(WARN,'#FFFBEB'),'quote':(G,A),'note':(G,A)}
status={'fail':('失败',BAD,'#FEF2F2'),'pass':('通过',GOOD,'#ECFDF5'),'blocked':('阻塞',WARN,'#FFFBEB')}
def validate_layout(data,files,errors):
    for c in data.get('cases',[]):
        for shot in c.get('screenshots',[]):
            if 'clip' not in shot:continue
            p=files.get(shot['source'])
            if not p or not p.is_file():continue
            try:
                with Image.open(p) as im:
                    x,y,u,v=shot['clip']
                    if not (x<u<=im.width and y<v<=im.height):errors.append('bad clip '+c['id'])
            except OSError:errors.append('bad image '+c['id'])
    for m in data['modules']:
        section=None
        for b in m['blocks']:
            if b['type']=='section':
                section=b.get('title')
            if 'section_title' in b and (b['type']!='chart' or b['section_title']!=section):
                errors.append('图表未放在所属小节内，预期小节为 '+b['section_title'])
            if b['type']=='text' and b.get('title') and b.get('tone'):
                errors.append('普通条目标题与提示框请选择一种样式')
            if b['type']=='table':
                n=len(b.get('headers',[]));rows=b.get('rows',[])
                if 'widths' in b and len(b['widths'])!=n:errors.append('table widths')
                if any(i>=len(rows) for i in b.get('highlight',[])):errors.append('highlight index')
                for i in b.get('matrix',[]):
                    if i>=n or any(i>=len(r) or not re.fullmatch('[01]{1,12}',str(r[i])) for r in rows):errors.append('binary matrix')
                if 'delta' in b and any(b['delta']>=len(r) or not re.fullmatch('[+-]?[0-9]+',str(r[b['delta']])) for r in rows):errors.append('delta column')
            if b['type']!='chart':continue
            if not b.get('panels') or not b['evidence']:errors.append('chart needs panels and evidence')
            for p in b.get('panels',[]):
                r=p['values'];n=len(r);k=p['kind'];q=len(r[0])
                ok=len(p['labels'])==n and all(len(v)==q and all(math.isfinite(a) for a in v) for v in r)
                ok &= all(i<n for i in p.get('focus',[]))
                for key in ['marks','offsets']:ok &= key not in p or len(p[key])==n
                for key in ['x','y']:ok &= key not in p or all(a<b for a,b in zip(p[key],p[key][1:]))
                if k=='scatter':ok &= q==2 and 'x' in p and 'y' in p
                if k in ('group','range'):ok &= q==2 and len(p.get('series',[]))==2
                if k=='bar':ok &= q==1
                if k=='lines':ok &= q>=2 and len(p.get('series',[]))==q and 'y' in p
                if k in ('bar','group'):ok &= all(t>=0 for v in r for t in v)
                if ok and k in ('lines','scatter'):
                    ok &= all(p['y'][0]<=v<=p['y'][-1] for row in r for v in (row if k=='lines' else [row[1]]))
                    if k=='scatter':ok &= all(p['x'][0]<=v[0]<=p['x'][-1] for v in r)
                if not ok:errors.append('chart dimensions or scale: '+p['title'])

@lru_cache(maxsize=32000)
def width(s,z=10,b=False):
    return pdfmetrics.stringWidth(s,'Bold' if b else 'Regular',z)
# Both wrapping and the exported PDF check use the same line-start rule.
NO_LINE_START='。，、！？：；）》”’】%…,.?!:;)]'
NO_LINE_END='《“‘（【(['

def guide_label(label,available):
    if width(label,8.5)<=available:return label
    low,high=0,len(label)
    while low<high:
        mid=(low+high+1)//2
        if width(label[:mid]+'…',8.5)<=available:low=mid
        else:high=mid-1
    return label[:low].rstrip(NO_LINE_END+' ')+'…'

def wrap(s,w,z=10,b=False):
    out=[]
    for line in str(s).split('\n'):
        buf=''
        for tok in re.findall(r'[a-zA-Z0-9_]+(?:[./_:\-][A-Za-z0-9_]+)*%?|.',line):
            if width(tok,z,b)>w:chunks=list(tok)
            else:chunks=[tok]
            for part in chunks:
                if buf and width(buf+part,z,b)>w:
                    if part==' ':continue
                    carry=''
                    while len(buf)>1 and ((not carry and part in NO_LINE_START) or buf[-1] in NO_LINE_END):
                        last=re.search(r'[A-Za-z0-9_]+(?:[./_:\-][A-Za-z0-9_]+)*%?$',buf)
                        j=last.start() if last and last.start() else len(buf)-1
                        carry=buf[j:]+carry;buf=buf[:j].rstrip()
                    out.append(buf.rstrip());buf=carry
                buf=(buf+part).lstrip()
        out.append(buf.rstrip())
    return out

class Box:
    def __init__(self,kind,h=0,**kw):
        self.kind=kind;self.h=h;self.cmd=[];self.nav=None;self.keep=False;self.new=False;self.headers=[]
        self.__dict__.update(kw)
    def text(self,x,y,t,z=10,color=D,b=False,align='l'):
        t=str(t);x-=width(t,z,b)*{'r':1,'c':.5,'l':0}[align]
        self.cmd.append(('t',x,y,t,z,color,b))
    def lines(self,x,y,ls,z=10,lh=16,color=D,b=False,align='l'):
        for i,t in enumerate(ls):self.text(x,y+i*lh,t,z,color,b,align)
        return y+len(ls)*lh
    def rect(self,x,y,w,h,c,stroke=None,r=0):self.cmd.append(('r',x,y,w,h,c,stroke,r))
    def rule(self,x,y,u,v,c=F,a=.55,dash=False):self.cmd.append(('l',x,y,u,v,c,a,dash))
    def dot(self,x,y,r,c,shape=0):self.cmd.append(('d',x,y,r,c,shape))
    def put(self,o,x,y):self.cmd.append(('b',x,y,o))
    def source(self,ids):
        if ids:
            self.source_ids=tuple(dict.fromkeys(ids))
            self.source_offset=len(self.cmd)
            ls=wrap(tr('来源')+'　'+sep().join(self.source_ids),W,7.5)
            self.source_height=3+11*len(ls)
            self.h=self.lines(W,self.h+3,ls,7.5,11,G,False,'r')
        self.h+=8
    def draw(self,c,left,top):
        for op,a,u,*v in self.cmd:
            x=left+a;y=PH-top-u
            if op=='t':
                t,z,color,b=v;c.setFillColor(HexColor(color));c.setFont('Bold' if b else 'Regular',z);c.drawString(x,y-z*.94,t)
            elif op=='unit':
                c.unit_origins.add((c.getPageNumber(),round(x,1),round(PH-y+v[0]*.94,1)))
            elif op=='b':v[0].draw(c,x,top+u)
            elif op=='r':
                w,h,col,edge,r=v;c.setFillColor(HexColor(col));c.setLineWidth(.65)
                if edge:c.setStrokeColor(HexColor(edge))
                c.roundRect(x,y-h,w,h,r,fill=1,stroke=int(bool(edge)))
            elif op=='l':
                xx,yy,col,sw,dash=v;c.setStrokeColor(HexColor(col));c.setLineWidth(sw)
                if dash:c.setDash([2,2])
                c.line(x,y,left+xx,PH-top-yy);c.setDash()
            elif op=='d':
                r,col,shape=v;c.setFillColor(HexColor(col))
                if shape%3==1:c.rect(x-r,y-r,2*r,2*r,fill=1,stroke=0)
                elif shape%3==2:
                    t=c.beginPath();t.moveTo(x,y+r*1.35);t.lineTo(x+r*1.15,y-r);t.lineTo(x-r*1.15,y-r);t.close();c.drawPath(t,fill=1,stroke=0)
                else:c.circle(x,y,r,fill=1,stroke=0)
            elif op=='i':
                path,iw,ih,clip,w,h=v;x1,y1,x2,y2=clip
                s=min(w/(x2-x1),h/(y2-y1));dx=(w-s*(x2-x1))/2;dy=(h-s*(y2-y1))/2
                c.saveState();t=c.beginPath();t.rect(x+dx,y-h+dy,w-2*dx,h-2*dy);c.clipPath(t,stroke=0,fill=0)
                c.drawImage(str(path),x+dx-s*x1,y-dy-s*(ih-y1),iw*s,ih*s,mask='auto');c.restoreState()

def paragraph(text,ids=(),tone=None):
    inset=13 if tone else 0;ls=wrap(text,W-2*inset)
    for i in range(0,len(ls),39):
        part=ls[i:i+39];o=Box('text',16*len(part)+(15 if tone else 0))
        if tone:
            c,bg=tones[tone];o.rect(0,0,W,o.h,bg,c if tone=='final' else None,3);o.rect(0,0,2.6,o.h,c)
        o.lines(inset,7 if tone else 0,part,color=N if tone=='blue' else D)
        o.source(ids if i+39>=len(ls) else []);yield o

def list_item(title,body,ids):
    """A plain list item with a bold heading and a hanging indent."""
    heading=wrap(title,W-14,10,True)
    lines=wrap(body,W-14)
    for start in range(0,len(lines),36):
        box=Box('list_item')
        y=0
        if not start:
            box.dot(4,6,1.65,N)
            y=box.lines(14,0,heading,10,16,N,True)+2
        box.h=box.lines(14,y,lines[start:start+36])
        box.source(ids if start+36>=len(lines) else [])
        yield box

# Only recognized unit suffixes are normalized. Do not alter qualifiers or IDs.
UNIT_END=re.compile(r'\s*[（(]\s*(%|％|‰|ms|s|min|h|μs|µs|ns|MiB|GiB|MB|GB|KB|KiB|B|fps|Hz|kHz|MHz|W|℃|°C|次|张|个|条|秒|毫秒|分钟|小时|帧|段|路|台|人|天|页)\s*[）)]$')
def display_table(b):
    headers=[UNIT_END.sub(lambda m:' ('+m[1].replace('％','%')+')',h) for h in b['headers']]
    rows=[list(row) for row in b['rows']]
    for i,h in enumerate(headers):
        if not UNIT_END.search(h) or i in b.get('matrix',[]) or i==b.get('delta'):
            continue
        cells=[str(row[i]) for row in rows if str(row[i]) not in ('—','-','')]
        if not cells or not all(re.fullmatch(r'[-+]?\d+(?:\.\d+)?',c) for c in cells):
            continue
        precision=max(len(c.partition('.')[2]) for c in cells)
        if not precision:continue
        # Preserve source precision exactly. No float conversion or rounding.
        for row in rows:
            val=str(row[i])
            if val in ('—','-',''):continue
            whole,_,fraction=val.partition('.')
            row[i]=whole+'.'+fraction.ljust(precision,'0')
    return dict(b,headers=headers,rows=rows)

def table(b):
    heads=b['headers'];rs=b['rows'];n=len(heads);weights=b.get('widths',[1]*n)
    ws=[W*x/sum(weights) for x in weights];z=8.5 if b.get('compact') else 9;lh=z*1.45
    numeric=[]
    for column in zip(*rs):
        cells=list(map(str,column))
        numeric.append(any(re.search('[0-9]',s) for s in cells)
                       and all(re.fullmatch(r'[\s0-9.+%/,—−-]*',s) for s in cells))
    def row(r,j):
        hi=j in b.get('highlight',[]);head=j<0
        lines=[wrap(t,w-13,z,head or hi and i==0) for i,(t,w) in enumerate(zip(r,ws))]
        rh=max(map(len,lines))*lh+(6 if b.get('compact') else 9)+(1 if head else 0)
        o=Box('row',rh)
        if head or hi:o.rect(0,0,W,rh,A if head else H)
        o.rule(0,rh,W,rh,F if not head else ui.PALETTES['slate']['header_rule'],.45 if not head else .75)
        x=0
        for i,(t,w) in enumerate(zip(r,ws)):
            right=numeric[i] or bool(b.get('changes')) and i in (3,4,5);col=N if head or hi and i==0 else D
            if not head and i==5 and b.get('changes'):
                col={'better':GOOD,'worse':BAD,'neutral':G}[b['changes'][j]]
            if not head and i==b.get('delta'):col=GOOD if int(t)>0 else BAD if int(t)<0 else G
            if i in b.get('matrix',[]) and not head:
                step=min((w-10)/len(t),18)
                for k,ch in enumerate(t):
                    a=x+w-6-(len(t)-k-.5)*step
                    o.rect(a-step*.42,rh/2-6.5,step*.84,13,BLUE if ch=='1' else ui.PALETTES['slate']['empty_cell'],r=1.5)
                    o.text(a,rh/2-5,ch,8,WHITE if ch=='1' else G,True,'c')
            else:o.lines(x+w-6 if right else x+6,(rh-len(lines[i])*lh)/2+1,lines[i],z,lh,col,head or hi and i==0,'r' if right else 'l')
            if not head and t=='%' and i==b.get('unit_column'):
                o.cmd.append(('unit',*o.cmd[-1][1:3],z))
            x+=w
        return o
    header=row(heads,-1);body=[row(r,j) for j,r in enumerate(rs)]
    while body:
        o=Box('table',header.h,headers=heads);o.put(header,0,0)
        while body and o.h+body[0].h<B-T-66:
            r=body.pop(0);o.put(r,0,o.h);o.h+=r.h
        if o.h==header.h:raise ValueError('单行超过一页，请按语义拆分表格')
        o.source(b['evidence']);yield o

def cards(cases,files,ids):
    def card(c,w):
        o=Box('case');tag,color,bg=status[c['status']]
        title=c['id']+'   '+c.get('scene','')
        y=o.lines(10,8,wrap(title,w-65,10,True),10,15,N,True)+6
        o.rect(w-54,7,46,16,bg,None,6);o.text(w-31,10,tr(tag),8,color,True,'c')
        shots=[s for s in c.get('screenshots',[]) if s['source'] in files]
        for i in range(0,len(shots),2):
            pair=shots[i:i+2];sw=(w-20)/len(pair);sh=137 if w<W else 156
            for j,s in enumerate(pair):
                path=files[s['source']]
                with Image.open(path) as im:iw,ih=im.size
                clip=s.get('clip',[0,0,iw,ih]);x=10+sw*j
                o.rect(x,y,sw-1,sh,A);o.cmd.append(('i',x,y,path,iw,ih,clip,sw-1,sh))
                if len(shots)>1 or s['role']=='reference':o.text(x,y+sh+2,(tr('参考截图') if s['role']=='reference' else tr('实际截图'))+' / '+s['source'],8,G)
            y+=sh+8+(13 if len(shots)>1 or pair[0]['role']=='reference' else 0)
        for k,label in [('input','输入'),('expected','预期'),('actual','实际')]:
            offset=60 if ui.lang=='en' else 37
            o.text(10,y,tr(label),8.5,G,True);y=o.lines(offset,y,wrap(c[k],w-offset-10,9),9,13.5)+3
        o.h=y+7;return o
    i=0
    while i<len(cases):
        pair=cases[i:i+2]
        if any(c.get('logs') or len(c.get('screenshots',[]))>1 for c in pair):pair=pair[:1]
        w=(W-12)/2 if len(pair)==2 else W
        sub=[card(c,w) for c in pair]
        if max(o.h for o in sub)>B-T-60:
            for c in pair:
                yield from paragraph(c['id']+'　'+tr(status[c['status']][0])+'\n'+tr('输入')+'  '+c['input']+'\n'+tr('预期')+'  '+c['expected']+'\n'+tr('实际')+'  '+c['actual'],[c['source']])
                for s in c.get('screenshots',[]):
                    if s['source'] not in files:continue
                    path=files[s['source']]
                    with Image.open(path) as im:iw,ih=im.size
                    o=Box('screenshot',238);o.text(0,0,tr('参考截图') if s['role']=='reference' else tr('实际截图'))
                    o.cmd.append(('i',0,18,path,iw,ih,s.get('clip',[0,0,iw,ih]),W,220));o.source([s['source']]);yield o
        else:
            o=Box('cases',max(q.h for q in sub))
            for j,q in enumerate(sub):o.rect(j*(w+12),0,w,o.h,WHITE,F,4);o.put(q,j*(w+12),0)
            o.source(ids+[c['source'] for c in pair]);yield o
        for c in pair:
            for lg in c.get('logs',[]):
                if lg['source'] not in files:continue
                p=files[lg['source']];ls=p.read_text(encoding='utf-8').splitlines()
                yield from paragraph(p.name+'   '+str(lg['start'])+'–'+str(lg['end'])+'\n'+'\n'.join(f'{n}: {ls[n-1]}' for n in range(lg['start'],lg['end']+1)),[lg['source']],'quote')
        i+=len(pair)

def chart(b):
    h=b.get('height',165);o=Box('chart',h);count=len(b['panels']);w=(W-12*(count-1))/count
    for j,p in enumerate(b['panels']):
        q=Box('plot',h);o.put(q,j*(w+12),0)
        labels=p['labels'];vals=p['values'];k=p['kind'];focus=p.get('focus',[]);series=p.get('series',[])
        q.rect(0,0,w,h,WHITE,F,4);q.text(10,7,p['title'],9,N,True)
        def legend(items):
            x=w-9
            for i,(t,c) in reversed(list(enumerate(items))):
                q.text(x,8,t,7.5,G,False,'r');x-=width(t,7.5)+7;q.dot(x,12,2.7,c,i);x-=12
            if x<width(p['title'],9,True)+2:raise ValueError('图例与标题过长，请缩短图题'+p["title"])
        def axis(ticks,lo,hi):return lambda v:lo+(hi-lo)*(v-ticks[0])/(ticks[-1]-ticks[0])
        if k in ('scatter','lines'):
            palette=[N,'#A06A42','#19786F','#7589AC','#8695A0','#775B82']
            if k=='lines':
                a=11
                for i,t in enumerate(labels):
                    q.dot(a+2,28,2.3,palette[i%6],i);q.text(a+8,24,t,6.9,G);a+=width(t,6.9)+14
                if a>w+4:raise ValueError('折线图例过宽')
            else:legend([(t,BLUE) for t in series])
            a,r,top,bottom=31,w-24,42 if k=="lines" else 29,h-24
            X=axis(p.get('x',[0,len(series)-1]),a,r);Y=axis(p['y'],bottom,top)
            for v in p['y']:
                q.rule(a,Y(v),r,Y(v));q.text(a-6,Y(v)-4,f'{v:g}',7.5,G,False,'r')
            for i,v in enumerate(p['x'] if k=='scatter' else series):
                x=X(v if k=='scatter' else i)
                if k=='scatter':q.rule(x,top,x,bottom)
                q.text(x,bottom+5,f'{v:g}' if k=='scatter' else v,7.5,G,False,'c')
            if k=='scatter':
                mx=X(statistics.median(v[0] for v in vals));my=Y(statistics.median(v[1] for v in vals))
                q.rule(mx,top,mx,bottom,ui.PALETTES['slate']['median'],.8,True);q.rule(a,my,r,my,ui.PALETTES['slate']['median'],.8,True)
                for i,(v,u) in enumerate(vals):
                    x,y=X(v),Y(u);col=N if i in focus else ui.PALETTES['slate']['muted_point']
                    q.dot(x,y,3.5 if i in focus else 2.7,col,p.get('marks',[0]*len(vals))[i])
                    if i in focus:
                        dx,dy=p.get('offsets',[[7,-10]]*len(vals))[i]
                        q.rule(x,y,x+dx,y+dy,col,.55);q.text(x+dx+(3 if dx>=0 else -3),y+dy-4,labels[i],8,N,True,'l' if dx>=0 else 'r')
            else:
                for i in reversed(range(len(vals))):
                    c=palette[i%6];v=vals[i]
                    for a1 in range(len(v)-1):
                        # Where paths coincide exactly, alternate their colors on the true coordinates.
                        shared=any(s[a1:a1+2]==v[a1:a1+2] for s in vals[i+1:])
                        underneath=any(s[a1:a1+2]==v[a1:a1+2] for s in vals[:i])
                        q.rule(X(a1),Y(v[a1]),X(a1+1),Y(v[a1+1]),c,1.65 if i in focus else 1.1,shared or (i>=3 and not underneath))
                for i,v in reversed(list(enumerate(vals))):
                    for a1,t in enumerate(v):
                        q.dot(X(a1),Y(t),2.55 if i in focus else 2.15,palette[i%6],i)
        else:
            if series:legend(list(zip(series,[ui.PALETTES['slate']['baseline'],N])))
            label_end=10+max(width(t,8,i in focus) for i,t in enumerate(labels))
            x=label_end+7;end=w-28;mh=(h-32)/len(vals)
            if k=='range':
                # Value order may reverse. Measure whichever label is actually on each side.
                left=max(width(f'{min(a,b):g}',7.5,b<a) for a,b in vals)
                right=max(width(f'{max(a,b):g}',7.5,b>=a) for a,b in vals)
                x=label_end+7+left+5
                end=w-9-right-5
            if x>=end or mh<(16 if k=='group' else 12):raise ValueError('图形区域不足')
            lo=min(0,min(map(min,vals)))
            hi=max(0,max(map(max,vals)))
            if p.get('zoom'):
                low,high=min(map(min,vals)),max(map(max,vals))
                pad=(high-low)*.15 or 1
                lo,hi=low-pad,high+pad
            scale=(end-x)/(hi-lo or 1)
            for i,(lab,row) in enumerate(zip(labels,vals)):
                y=25+mh*(i+.5);c=N if not focus or i in focus else ui.PALETTES['slate']['muted_bar']
                q.text(10,y-5,lab,8,D,i in focus)
                if k=='range':
                    u,v=[x+(z-lo)*scale for z in row]
                    q.rule(u,y,v,y,ui.PALETTES['slate']['connector'],2);q.dot(u,y,3,ui.PALETTES['slate']['baseline']);q.dot(v,y,3,N,1)
                    side=1 if u<=v else -1
                    q.text(u-5*side,y-4,f'{row[0]:g}',7.5,G,False,'r' if side>0 else 'l')
                    q.text(v+5*side,y-4,f'{row[1]:g}',7.5,N,True,'l' if side>0 else 'r')
                else:
                    for z,t in enumerate(row):
                        cy=y+(z-.5)*8 if k=='group' else y
                        q.rect(x,cy-3,t*scale,6,ui.PALETTES['slate']['baseline'] if k=='group' and not z else c)
                        q.text(x+t*scale+4,cy-4,f'{t:g}',7.5,N,True)
    o.source(b['evidence']);return o

def build(data,val,files,out,fontdir,chinese):
    for f in ('Regular','Bold'):pdfmetrics.registerFont(TTFont(f,str(fontdir/('NotoSansSC-'+f+'.ttf'))))
    width.cache_clear()
    meta=data['metadata'];title=meta['title'];items=[];md=['# '+title];nav=[]
    version='v'+meta['version'].lstrip('vV');project=meta['project']+'  '+version
    intro=project+'    /    '+meta['date']+('    /    '+tr('示例数据（合成）') if meta.get('example') else '')
    md.append(intro)
    o=Box('cover');o.rect(0,0,W,3,N)
    y=o.lines(0,15,wrap(title,W,21,True),21,30,N,True)
    y=o.lines(0,y+3,wrap(intro,W,9),9,14,G)+15
    kpis=meta.get('kpis',[])
    if kpis:
        w=(W+8)/len(kpis)-8
        for i,d in enumerate(kpis):
            x=i*(w+8);o.rect(x,y,w,59,A,None,4)
            if width(d['value'],14,True)>w-16 or width(d['label'],8)>w-16:raise ValueError('请缩短概览卡文字')
            o.text(x+8,y+9,d['value'],14,N,True);o.text(x+8,y+35,d['label'],8,G)
            md.append(d['value']+' · '+d['label'])
        y+=73
    o.h=y;items.append(o)
    def heading(label,level,path):
        z=12 if level else 15;lh=19 if level else 24
        e=dict(label=label,level=level,path=path,key='nav'+str(len(nav)));nav.append(e)
        o=Box('heading',nav=e,keep=True)
        o.h=o.lines(0,3,wrap(label,W,z,True),z,lh,N,True)+5
        items.append(o);md.append('#'*(level+2)+' '+label)
    def prose(txt,ids=[],tone=None,keep=False):
        items.extend(paragraph(txt,ids,tone));items[-1].keep=keep;md.append(('> ' if tone else '')+txt)
    def addtable(b):
        b=display_table(b)
        items.extend(table(b))
        def line(r):return '| '+' | '.join(str(x).replace('|',r'\|').replace('\n','<br>') for x in r)+' |'
        md.append('\n'.join([line(b['headers']),line(['---']*len(b['headers']))]+[line(r) for r in b['rows']]))
        if b.get('evidence'):md.append(tr('来源')+'  '+sep().join(b['evidence']))
    def plot(p,ids):
        p['zoom']=True
        p['title']=guide_label(p['title'],W-180)
        p['labels']=[guide_label(label,150) for label in p['labels']]
        items.append(chart(dict(panels=[p],height=46+23*len(p['labels']),evidence=ids)))
    if val.get('delta'):
        results.overview(val['delta'],prose)
        blocks=[b for m in data['modules'] for b in m['blocks'] if b['type']=='results']
        if not any('dataset' not in b for b in blocks):
            extra=[dict(type='results',dataset=d,evidence=[]) for d in dict.fromkeys(x['dataset'] for x in val['delta']['metrics']) if not any(b['dataset']==d for b in blocks)]
            if extra:data['modules'].append(dict(title=tr('变化明细'),blocks=extra))
    cmap={c['id']:c for c in data.get('cases',[])}
    for i,m in enumerate(data['modules'],1):
        mod=f'Section {i}   {m["title"]}' if ui.lang=='en' else f'{chinese(i)}、{m["title"]}';heading(mod,0,mod);items[-1].new=m.get('new_page',False);sec=0
        for b in m['blocks']:
            before=len(items);t=b['type'];ids=b['evidence']
            if t=='section':
                sec+=1;label=f'{i}.{sec} '+b['title'];heading(label,1,mod+' / '+label)
            elif t=='text' and b.get('title'):
                items.extend(list_item(b['title'],b['text'],ids))
                md.append('- **'+b['title']+'**  '+chr(10)+'  '+b['text'])
            elif t=='text':prose(b['text'],ids,b.get('tone'))
            elif t=='table':addtable(b)
            elif t=='chart':
                items.append(chart(b))
                for p in b['panels']:
                    md.append('**'+p['title']+'**  '+ ' / '.join(p.get('series',[]))+'\n\n'+'\n'.join('- '+t+'　'+' / '.join(map(str,vs)) for t,vs in zip(p['labels'],p['values'])))
            elif t=='results':
                results.results(data,val,b,prose,addtable,plot)
            elif t=='criteria':
                if data['criteria']:results.rules(data,addtable)
                else:prose(tr('未提供验收标准，结论待定。'),ids,'warning')
            elif t=='assessment':
                prose(tr('验收结论')+'  '+tr(val['assessment']),ids,'blue' if val['assessment']=='通过' else 'warning')
                for key in ['fail','blocked']:
                    names=[c['id'] for c in cmap.values() if c['status']==key]
                    if names:prose(tr(status[key][0])+' '+tr('用例')+'  '+sep().join(names))
                for c in data['criteria']:
                    group=[e for e in val['evaluations'] if e['criterion']==c['id']]
                    failed=[e['row'] for e in group if not e['passed']]
                    if group:prose(tr('条件')+' '+c['id']+'  '+str(len(group)-len(failed))+'/'+str(len(group))+' '+tr('条符合')+(' · '+tr('未达标记录')+' '+sep().join(failed) if failed else ''),[group[0]['measurement_source'],c['source']])
                for s in val['missing']:prose(tr(s))
            elif t in ('cases','case_details'):
                cs=[cmap[k] for k in b.get('case_ids',cmap)]
                items.extend(cards(cs,files,ids))
                for c in cs:
                    md.extend(['#### '+c['id']+' · '+tr(status[c['status']][0]),tr('输入')+'  '+c['input'],tr('预期')+'  '+c['expected'],tr('实际')+'  '+c['actual']])
                    for shot in c.get('screenshots',[]):
                        if shot['source'] in files:md.append(f"![{shot['role']} · {shot['source']}](attachments/{files[shot['source']].name})")
                    for log in c.get('logs',[]):
                        if log['source'] in files:
                            p=files[log['source']];md.extend(f'{p.name}:{n} {line}' for n,line in enumerate(p.read_text(encoding='utf-8').splitlines(),1) if log['start']<=n<=log['end'])
            if len(items)>before:
                items[before].new=b.get('new_page',False)
                if b.get('keep'):items[-1].keep=True
            if ids and t not in ('table','results','criteria'):md.append(tr('来源')+'　'+sep().join(ids))
    if val.get('delta') and (len(val['delta']['fixed'])>2 or len(val['delta']['new_failures'])>2 or val['delta']['removed_cases'] or val['delta']['added_cases']):
        for key,label in [('fixed','已修复'),('new_failures','新增失败'),('added_cases','新增用例'),('removed_cases','移除用例')]:
            names=val['delta'][key]
            if names:prose(tr(label)+'  '+sep().join(names))
    if not any(b['type']=='assessment' for m in data['modules'] for b in m['blocks']):
        for s in val['missing']:
            if s.startswith('缺少验收标准') and any('缺少业务验收标准' in l for l in md):continue
            prose(tr(s),[],'warning')
    if meta.get('guide'):
        items.insert(next((i for i,o in enumerate(items) if o.nav and o.nav['level']==0 and o.nav!=nav[0]),len(items)),Box('guide',25+math.ceil(len(data['modules'])/2)*19))
    # Keep a complete citation on each bounded group, including wrapped source lines.
    group_height=0
    for a,b in zip(items,items[1:]):
        group_height+=a.h
        if (not b.new and a.kind in ('chart','table','text','list_item')
                and b.kind in ('text','table','list_item')
                and getattr(a,'source_ids',None)==getattr(b,'source_ids',())
                and group_height-a.source_height+b.h<=B-T-48):
            del a.cmd[a.source_offset:]
            a.h-=a.source_height
            group_height-=a.source_height
            a.keep=True
        else:
            group_height=0
    pages=[[]];y=T;path=nav[0]['path'];starts={};flow=[]
    for i,o in enumerate(items):
        size=o.h;k=i
        while items[k].keep and k+1<len(items):
            k+=1;size+=items[k].h
        if size>B-T:size=o.h
        if o.h>B-T:raise ValueError('内容块过高 '+o.kind)
        if pages[-1] and (o.new or y+size>B):pages.append([]);y=T
        n=len(pages)
        if o.nav:
            o.nav.update(page=n,y=y);path=o.nav['path']
        starts.setdefault(n,path);pages[-1].append((o,y))
        flow.append(dict(page=n,y=y,bottom=y+o.h,kind=o.kind,headers=o.headers))
        y+=o.h
    pdf=Canvas(str(out/'report.pdf'),pagesize=(PW,PH),pageCompression=1)
    pdf.unit_origins=set()
    pdf.setTitle(title+' '+version);pdf.setAuthor(meta['project']);pdf.setSubject(tr('测试报告'))
    links=[]
    for n,page in enumerate(pages,1):
        hdr=Box('header');hdr.rule(0,34,W,34)
        trail=starts[n];sz=9
        while sz>7 and width(trail,sz)>W-(100 if ui.lang=='en' else 60):sz-=.25
        if width(trail,sz)>W-(100 if ui.lang=='en' else 60):raise ValueError('面包屑过长，请精简标题')
        hdr.text(0,15,trail,sz,N,True);hdr.text(W,16,tr('执行摘要') if n==1 and kpis else tr('返回首页'),8,BLUE,False,'r')
        hdr.rule(0,PH-38,W,PH-38)
        footer=project+'   ·   '+meta['date']
        hdr.text(0,PH-29,footer,8,G);hdr.text(W,PH-29,tr('第 {} / {} 页').format(n,len(pages)),8,G,False,'r')
        hdr.draw(pdf,L,0)
        if n==1:pdf.bookmarkPage('home')
        pdf.linkRect('', 'home',(PW-L-(92 if ui.lang=="en" else 43),PH-30,PW-L,PH-11),relative=0,thickness=0);links.append((n,1))
        for o,y in page:
            if o.nav:
                e=o.nav;pdf.bookmarkPage(e['key'],fit='XYZ',left=0,top=PH-y+12,zoom=0);pdf.addOutlineEntry(e['label'],e['key'],e['level'])
            if o.kind=='guide':
                o.text(0,1,tr('章节导航'),10,N,True)
                mods=[e for e in nav if e['level']==0];nr=math.ceil(len(mods)/2)
                for j,e in enumerate(mods):
                    x=j//nr*(W/2+10);u=j%nr*19+21;w=W/2-10
                    number=f"{e['page']:02}"
                    available=w-max(20,width(number,8.5,True)+8)
                    label=guide_label(e['label'],available)
                    o.rule(x,u+15,x+w,u+15);o.text(x,u,label,8.5,N)
                    o.text(x+w,u,number,8.5,BLUE,True,'r')
                    pdf.linkRect('',e['key'],(L+x,PH-y-u-15,L+x+w,PH-y-u+1),relative=0,thickness=0);links.append((n,e['page']))
            o.draw(pdf,L,y)
        pdf.showPage()
    pdf.save();(out/'previews').mkdir()
    def dump(name,d):(out/name).write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf8')
    dump('layout.json',dict(pages=len(pages),navigation=nav,page_start_paths=starts,flow_positions=flow,margin_pt=L))
    (out/'report.md').write_text('\n\n'.join(md),encoding='utf8')
    with fitz.open(out/'report.pdf') as doc:
        hits=[];actual=[];texts=[];punct=[]
        for n,page in enumerate(doc,1):
            page.get_pixmap(matrix=fitz.Matrix(1.45,1.45)).save(out/'previews'/f'page-{n:03}.png')
            actual.extend((n,l.get('page',-1)+1) for l in page.get_links())
            texts.append(''.join(page.get_text().split()))
            for block in page.get_text('dict',flags=0)['blocks']:
                for line in block.get('lines',[]):
                    x,y,u,v=line['bbox'];s=''.join(t['text'] for t in line['spans'])
                    if x<L-2 or u>PW-L+2 or y<0 or v>PH:hits.append([n,s])
                    # Exempt only a single percent sign at an actual measurement unit cell.
                    if s.strip()=='%':
                        ox,oy=line['spans'][0]['origin']
                        if (n,round(ox,1),round(oy,1)) in pdf.unit_origins:continue
                    if s.lstrip().startswith(tuple(NO_LINE_START)):punct.append([n,s])
        checks=dict(links=sorted(actual)==sorted(links),bookmarks=[a[:3] for a in doc.get_toc()]==[[e['level']+1,e['label'],e['page']] for e in nav],
            body_right_boundary=not hits,boundary_findings=hits,leading_punctuation=punct,full_width=True,
            table_headers=all(''.join(h.split()) in texts[row['page']-1] for row in flow for h in row['headers']),
            headings_within_body=all(T<=e['y']<B for e in nav),pagination=all(row['bottom']<=B and (row['kind']!='heading' or i+1<len(flow) and flow[i+1]['page']==row['page']) for i,row in enumerate(flow)),
            visual_review='pending',semantic_review='pending',data_validation=not val['errors'])
        dump('checks.json',checks)

