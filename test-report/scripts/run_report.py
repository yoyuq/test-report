"""Offline evidence-based test report generator. Python 3.10+."""
import ui,metrics as engine
import argparse,csv,hashlib,json,math,shutil,sys,unicodedata
from pathlib import Path
from xml.sax.saxutils import escape
import jsonschema
from reportlab.platypus import BaseDocTemplate,PageTemplate,Frame,Paragraph,Spacer,Table,TableStyle,KeepTogether,Image
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib import colors
import pymupdf as fitz
from sidebar import plan_sidebar, draw_sidebar, check_sidebar
ROOT=Path(__file__).resolve().parents[1]
def dump(p,x): p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
def read(p): return json.loads(p.read_text(encoding='utf-8-sig'),parse_constant=lambda x: (_ for _ in ()).throw(ValueError('nonfinite JSON '+x)))
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def validate(data,base):
    errors=[]; missing=[]; metrics={}; files={}; rows={}
    for e in jsonschema.Draft202012Validator(read(ROOT/'assets/input.schema.json')).iter_errors(data): errors.append('/'.join(map(str,e.path))+': '+e.message)
    if errors:return dict(errors=errors,missing=missing,metrics=metrics,assessment='待定'),files,rows
    def unique(items,label):
        ids=[x['id'] for x in items]
        if len(ids)!=len(set(ids)):errors.append(label+' duplicate ID')
    for key in ['sources','datasets','criteria','cases']: unique(data.get(key,[]),key)
    sources={x['id']:x for x in data['sources']}; datasets={x['id']:x for x in data['datasets']}; caseids={x['id'] for x in data.get('cases',[])}
    def ref(s):
        if s not in sources:errors.append('unknown source '+s)
    for s in data['sources']:
        p=(base/s['path']).resolve(); files[s['id']]=p
        if not p.is_file():missing.append('附件缺失: '+s['id'])
        if s.get('version') and s['version']!=data['metadata']['version']:errors.append('source version conflict '+s['id'])
        if p.is_file() and s.get('sha256') and sha(p)!=s['sha256'].lower():errors.append('source hash mismatch '+s['id'])
    evaluations=engine.evaluate(data,files,base,errors,missing,metrics,rows,ref)
    if not data['criteria']:missing.append('缺少验收标准，不能直接宣布通过')
    for d in datasets:
        if not any(c['dataset']==d for c in data['criteria']):missing.append('数据集缺验收标准: '+d)
    for case in data.get('cases',[]):
        ref(case['source'])
        for shot in case.get('screenshots',[]):
            ref(shot['source']); p=files.get(shot['source'])
            if p and p.is_file():
                try:
                    from PIL import Image as PI
                    with PI.open(p) as im:im.verify()
                except Exception as e:errors.append('invalid screenshot '+str(e))
        for log in case.get('logs',[]):
            ref(log['source']);p=files.get(log['source'])
            if p and p.is_file():
                try:
                    lines=p.read_text(encoding='utf-8').splitlines()
                    if not 1<=log['start']<=log['end']<=len(lines):errors.append('invalid log range '+case['id'])
                except Exception as e:errors.append('invalid log '+str(e))
    for mod in data['modules']:
        for b in mod['blocks']:
            for s in b['evidence']:ref(s)
            if b['type']=='text' and 'text' not in b:errors.append('text block missing text')
            if b['type']=='section' and 'title' not in b:errors.append('section missing title')
            if b['type']=='table' and (not b.get('headers') or not b.get('rows') or any(len(row)!=len(b['headers']) for row in b.get('rows',[]))):errors.append('invalid table dimensions')
            if 'dataset' in b and b['dataset'] not in datasets:errors.append('unknown results dataset')
            if any(c not in caseids for c in b.get('case_ids',[])):errors.append('unknown case ID')
    from fullwidth import validate_layout
    validate_layout(data,files,errors)
    fail=any(not e['passed'] for e in evaluations) or any(c['status']=='fail' for c in data.get('cases',[]))
    pending=bool(missing) or any(c['status']=='blocked' for c in data.get('cases',[]))
    return dict(errors=errors,missing=list(dict.fromkeys(missing)),metrics=metrics,evaluations=evaluations,case_results={k:sum(c['status']==k for c in data.get('cases',[])) for k in ('pass','fail','blocked')},assessment='待定' if not data['criteria'] else '不通过' if fail else '待定' if pending else '通过'),files,rows
def plain(c):
    if isinstance(c,(list,tuple)):return ''.join(plain(x) for x in c)
    return c.getPlainText() if hasattr(c,'getPlainText') else str(c)
def normalized(t):return ''.join(unicodedata.normalize('NFKC',t).split())
CN=list('一二三四五六七八九十')
def chinese(i):
    return CN[i-1] if i<=10 else ('十'+CN[i%10-1] if i<20 else CN[i//10-1]+'十'+(CN[i%10-1] if i%10 else '')) if i<100 else str(i)
def render(data,val,files,out,fontdir):
    for name in ['Regular','Bold']:pdfmetrics.registerFont(TTFont(name,str(fontdir/('NotoSansSC-'+name+'.ttf'))))
    styles={k:ParagraphStyle(k,fontName='Bold' if k in ['h','s'] else 'Regular',fontSize=z,leading=l,spaceAfter=6,wordWrap='CJK',keepWithNext=k in ['h','s']) for k,z,l in [('p',10,15),('h',15,22),('s',12,18),('small',8,12)]}
    P=lambda t,k='p':Paragraph(escape(str(t)).replace('\n','<br/>'),styles[k])
    width=400; story=[]; md=[]; titlepaths={}; tableheaders=[]
    def add(t,k='p'):
        p=P(t,k); story.append(p);md.append(t);return p
    def table(headers,rr):
        if not rr:return
        cells=[[P(x,'small') for x in headers]]+[[P(x,'small') for x in row] for row in rr]
        t=Table(cells,colWidths=[width/len(headers)]*len(headers),repeatRows=1,hAlign='LEFT')
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e7eef5')),('VALIGN',(0,0),(-1,-1),'TOP'),('LINEBELOW',(0,0),(-1,0),.5,colors.grey),('BOTTOMPADDING',(0,0),(-1,-1),6)]))
        story.extend([t,Spacer(1,8)]);md.extend([' | '.join(map(str,headers))]+[' | '.join(map(str,r)) for r in rr]);tableheaders.append(headers)
    meta=data['metadata'];add(meta['title'],'h');add('项目：'+meta['project']+'　版本：'+meta['version']+'　日期：'+meta['date']+('　示例数据（合成）' if meta.get('example') else ''))
    for i,m in enumerate(data['modules'],1):
        mod=f'{chinese(i)}、{m["title"]}'; p=add(mod,'h');p.nav=(mod,mod,0);section=0
        for b in m['blocks']:
            t=b['type']
            if t=='section':
                section+=1;label=f'{i}.{section} {b["title"]}';p=add(label,'s');p.nav=(label,mod+' / '+label,1)
            elif t=='text':add(b['text'])
            elif t=='table':table(b['headers'],b['rows'])
            elif t=='results':
                for did,rr in val['metrics'].items():
                    if b.get('dataset',did)!=did:continue
                    add('数据集 '+did+'；P95 来自来源汇总值，仅转换单位。')
                    table(['记录','总数/失败','错误率','P95(ms)','目标/实际负载'],[[r['id'],f'{r["total"]}/{r["failed"]}',f'{r["error_rate"]:.2%}',f'{r["p95_ms"]:g}',f'{r["target_load"]:g}/{r["actual_load"]:g}'] for r in rr])
            elif t=='criteria':
                for c in data['criteria']:add(f'{c["id"]}：{c["dataset"]} / {c["metric"]} {c["op"]} {c["value"]}；来源 {c["source"]}')
                if not data['criteria']:add('验收标准缺失，结论待定。')
            elif t=='assessment':
                add('判定：'+val['assessment'])
                for e in val['evaluations']:add(f'{e["criterion"]} / {e["row"]}：'+('符合' if e['passed'] else '不符合'))
                for item in val['missing']:add(item)
            elif t in ['cases','case_details']:
                for c in data.get('cases',[]):
                    if c['id'] not in b.get('case_ids',[x['id'] for x in data.get('cases',[])]):continue
                    group=[P(c['id']+'　'+{'pass':'通过','fail':'失败','blocked':'阻塞'}[c['status']],'s')]
                    for label,key in [('输入','input'),('预期','expected'),('实际','actual')]:group.append(P(label+'：'+c[key]))
                    shots=[]
                    for shot in c.get('screenshots',[]):
                        pp=files.get(shot['source'])
                        if not pp or not pp.is_file():continue
                        im=Image(str(pp));iw=im.imageWidth;ih=im.imageHeight;im.drawWidth=180;im.drawHeight=180*ih/iw
                        if im.drawHeight>220: im.drawWidth*=220/im.drawHeight; im.drawHeight=220
                        shots.append([P(('参考截图' if shot['role']=='reference' else '实际截图')+' / '+shot['source'],'small'),im])
                    if shots:
                        for n in range(0,len(shots),2):group.append(Table([[x for x in shots[n:n+2]]],colWidths=[200]*len(shots[n:n+2]),style=[('VALIGN',(0,0),(-1,-1),'TOP')]))
                    for log in c.get('logs',[]):
                        pp=files.get(log['source'])
                        if pp and pp.is_file():
                            lines=pp.read_text(encoding='utf-8').splitlines();group.append(P(f'{pp.name}:{log["start"]}-{log["end"]}','small'))
                            for n in range(log['start']-1,log['end']):group.append(P(f'{n+1}: '+lines[n],'small'))
                    story.append(KeepTogether(group));md.extend([c['id']+' '+c['status'], '输入：'+c['input'],'预期：'+c['expected'],'实际：'+c['actual']])
                    for log in c.get('logs',[]):
                        pp=files.get(log['source'])
                        if pp and pp.is_file():md.extend([f'{pp.name}:{n+1} '+line for n,line in enumerate(pp.read_text(encoding='utf-8').splitlines()) if log['start']<=n+1<=log['end']])
                    for shot in c.get('screenshots',[]):md.append(f'{shot["role"]}: {shot["source"]}')
            if b['evidence']:add('来源：'+', '.join(b['evidence']),'small')
    if val['missing'] and not any(b['type']=='assessment' for m in data['modules'] for b in m['blocks']):add('资料核对：'+'；'.join(val['missing']))
    class Doc(BaseDocTemplate):
        def __init__(self,path):
            super().__init__(str(path),pagesize=(595.28,841.89),leftMargin=165,rightMargin=30,topMargin=66,bottomMargin=42)
            self.addPageTemplates(PageTemplate('body',frames=[Frame(165,42,400,733,leftPadding=0,rightPadding=0,topPadding=0,bottomPadding=0)]))
            self.nav=[];self.positions=[];self.context=meta['title'];self.starts={}
            self.active_by_page={};self.module_index=None;self.section_index=None
        def afterFlowable(self,f):
            if self.frame is None:return
            # Page/frame control actions and spacers contain no report content.
            if not isinstance(f,(Paragraph,Table,Image)):return
            if hasattr(f,'nav'):
                label,self.context,level=f.nav;self.nav.append(dict(label=label,path=self.context,level=level,page=self.page,y=self.frame._y))
                if level==0:
                    self.module_index=len(self.nav)-1;self.section_index=None
                else:self.section_index=len(self.nav)-1
            active=self.active_by_page.setdefault(self.page,set())
            active.update(i for i in (self.module_index,self.section_index) if i is not None)
            self.starts.setdefault(self.page,self.context)
            self.positions.append(dict(page=self.page,y=self.frame._y,kind=type(f).__name__,headers=[plain(c) for c in f._cellvalues[0]] if isinstance(f,Table) and f.repeatRows else []))
    tmp=out/'body.pdf';doc=Doc(tmp);doc.build(story)
    if doc.nav:doc.starts[1]=doc.nav[0]['path']
    pdf=fitz.open(tmp);nav=doc.nav
    font=fitz.Font(fontfile=str(fontdir/'NotoSansSC-Regular.ttf'))
    bold_font=fitz.Font(fontfile=str(fontdir/'NotoSansSC-Bold.ttf'))
    sidebar_rows=plan_sidebar(nav,bold_font)
    def write(page,x,y,text,size=8):
        w=fitz.TextWriter(page.rect);w.append((x,y),text,font=font,fontsize=size);w.write_text(page)
    for n,page in enumerate(pdf):
        draw_sidebar(page,nav,sidebar_rows,doc.active_by_page.get(n+1,set()),font,bold_font)
        write(page,165,32,doc.starts.get(n+1,meta['title']),9)
        write(page,165,820,meta['date'],8);write(page,525,820,f'{n+1} / {len(pdf)}',8)
    pdf.set_toc([[e['level']+1,e['label'],e['page']] for e in nav]);pdf.subset_fonts();pdf.save(out/'report.pdf',garbage=4,deflate=True);pdf.close();tmp.unlink()
    final=fitz.open(out/'report.pdf');(out/'previews').mkdir()
    links_ok=True;boundaries=[]
    for n,p in enumerate(final):
        p.get_pixmap(matrix=fitz.Matrix(1.2,1.2)).save(out/'previews'/f'page-{n+1:03}.png')
        links_ok &= len(p.get_links())==len(nav) and all(x.get('page',-1)==e['page']-1 for x,e in zip(p.get_links(),nav))
        for block in p.get_text('dict')['blocks']:
            if block.get('type')==1 and block['bbox'][2]>566:boundaries.append(dict(page=n+1,image_bbox=list(block['bbox'])))
            for line in block.get('lines',[]):
                for span in line['spans']:
                    x0,y0,x1,y1=span['bbox']
                    if x0>=164 and y0>40 and y0<800 and (x1>566 or y1>800):boundaries.append(dict(page=n+1,text=span['text']))
    sidebar_findings=check_sidebar(final,sidebar_rows,doc.active_by_page)
    dump(out/'layout.json',dict(pages=len(final),navigation=nav,page_start_paths=doc.starts,flow_positions=doc.positions,sidebar_rows=sidebar_rows,page_active_navigation={p:sorted(indices) for p,indices in doc.active_by_page.items()}))
    dump(out/'checks.json',dict(links=bool(links_ok),bookmarks=len(final.get_toc())==len(nav),body_right_boundary=not boundaries,boundary_findings=boundaries,table_headers=all(all(normalized(h) in normalized(final[pos['page']-1].get_text()) for h in pos['headers']) for pos in doc.positions if pos['headers']),headings_within_body=all(42<=e['y']<=775 for e in nav),visual_review='pending',semantic_review='pending',data_validation=not val['errors']))
    checks=read(out/'checks.json');checks.update(sidebar=not sidebar_findings,sidebar_findings=sidebar_findings);dump(out/'checks.json',checks)
    (out/'report.md').write_text('\n\n'.join(md),encoding='utf-8');final.close()
def bundle(data,files,out):
    copied={};index=[];(out/'attachments').mkdir(parents=True)
    originals={s['id']:s.get('original') for s in data['sources']}
    for sid,p in files.items():
        if p.is_file():
            name=f'{len(index)+1:03}'+p.suffix
            dest=out/'attachments'/name
            shutil.copy2(p,dest)
            copied[sid]=dest
            original=originals[sid] or p.name
            index.append(dict(id=sid,original=original,path='attachments/'+name,sha256=sha(dest)))
    lookup={x['id']:x for x in index}
    for s in data['sources']:
        entry=lookup.get(s['id'])
        if entry:
            if s.get('sha256',entry['sha256']).lower()!=entry['sha256']:
                raise ValueError('Attachment changed '+s['id'])
            s.update(path=entry['path'],sha256=entry['sha256'],original=entry['original'])
        else:
            s['path']='attachments/missing-'+hashlib.sha256(s['id'].encode()).hexdigest()[:12]
    for d in data['datasets']:
        d['path']=next(s['path'] for s in data['sources'] if s['id']==d['source'])
    dump(out/'source-input.json',data);dump(out/'evidence-index.json',index)
    return copied

def localized(val):
    return dict(val,assessment=ui.tr(val['assessment']),missing=list(map(ui.tr,val['missing'])))

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('input',type=Path)
    ap.add_argument('--out-dir',type=Path,required=True)
    ap.add_argument('--validate-only',action='store_true')
    ap.add_argument('--font-dir',type=Path,default=ROOT/'assets/fonts')
    ap.add_argument('--legacy-sidebar',action='store_true')
    ap.add_argument('--baseline',type=Path)
    ap.add_argument('--lang',choices=['zh','en'])
    ap.add_argument('--theme',help='slate, graphite, forest or path to palette JSON')
    args=ap.parse_args()
    out=args.out_dir
    if out.exists() and any(out.iterdir()):
        print('Output must be new/empty; refusing overwrite',file=sys.stderr);return 2
    out.mkdir(parents=True,exist_ok=True)
    try:
        base=args.input.resolve().parent
        data=read(args.input)
        val,files,_=validate(data,base)
        opts=data.get('render',{})
        lang=args.lang or opts.get('lang','zh')
        theme=args.theme or opts.get('theme','slate')
        if theme not in ui.PALETTES and not args.theme:theme=str(base/theme)
        palette=ui.configure(lang,theme)
        baseline=args.baseline or (base/opts['baseline'] if opts.get('baseline') else None)
        dump(out/'validation.json',localized(val))
        if val['errors']:return 1
        if args.legacy_sidebar and (baseline or lang!='zh' or theme!='slate' or any('metrics' in d for d in data['datasets'])):
            raise ValueError('Custom metrics, comparisons and UI options need full-width mode')
        if baseline:
            old=read(baseline)
            prev,prior_files,_=validate(old,baseline.resolve().parent)
            dump(out/'baseline-validation.json',localized(prev))
            if prev['errors']:raise ValueError('Invalid baseline: '+' | '.join(prev['errors']))
            if old['metadata']['project']!=data['metadata']['project']:
                raise ValueError('Baseline project mismatch')
            delta=engine.compare(old,prev,data,val)
            for k in ('baseline_missing','current_missing'):delta[k]=list(map(ui.tr,delta[k]))
            dump(out/'delta.json',delta)
            val['delta']=delta
        if args.validate_only:return 0
        data['render']=dict(lang=lang,theme=theme)
        if baseline:
            old.pop('render',None)
            bundle(old,prior_files,out/'baseline')
            data['render']['baseline']='baseline/source-input.json'
        if theme not in ui.PALETTES:
            dump(out/'theme.json',palette)
            data['render']['theme']='theme.json'
        copied=bundle(data,files,out)
        if args.legacy_sidebar:
            if any(b['type']=='chart' for m in data['modules'] for b in m['blocks']):
                raise ValueError('图表需要全宽模式')
            render(data,val,copied,out,args.font_dir)
        else:
            from fullwidth import build
            build(data,val,copied,out,args.font_dir,chinese)
        return 0
    except Exception as e:
        dump(out/'validation.json',dict(errors=[str(e)],assessment=ui.tr('待定')))
        print(str(e),file=sys.stderr);return 1
if __name__=='__main__':sys.exit(main())
