import argparse,copy,json,subprocess,sys,tempfile,shutil,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def run(inp,out):return subprocess.run([sys.executable,str(ROOT/'scripts/run_report.py'),str(inp),'--out-dir',str(out)],capture_output=True,text=True,encoding='utf-8',errors='replace')
def pdf_checks_pass(checks):
    required=('links','bookmarks','body_right_boundary','table_headers','headings_within_body','full_width','pagination')
    return all(checks[k] for k in required) and not checks['leading_punctuation']

def check_layout_edges(base,work,tests):
    import pymupdf
    from fullwidth import NO_LINE_START,wrap,width
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    pdfmetrics.registerFont(TTFont('Regular',str(ROOT/'assets/fonts/NotoSansSC-Regular.ttf')))
    width.cache_clear()
    chars='。，、！？：；）》”’】%…,.?!:;)]'
    protected=all(wrap('甲乙'+ch+'丙',width('甲乙'))[1].startswith('乙'+ch) for ch in chars)
    tests.append(dict(name='line-start-wrap',passed=protected and set(chars)==set(NO_LINE_START)))
    def record(name,ok):tests.append(dict(name=name,passed=bool(ok)))
    def render(name,d):
        inp=work/(name+'.json')
        inp.write_text(json.dumps(d,ensure_ascii=False),encoding='utf8')
        folder=work/name
        proc=run(inp,folder)
        if proc.returncode:raise RuntimeError(proc.stderr)
        return folder,json.loads((folder/'checks.json').read_text(encoding='utf8'))
    data=copy.deepcopy(base)
    data['metadata']['guide']=True
    long_title='用于验证首页双栏导航在超长章节名称下仍然保留页码与跳转目标的示例'
    seq=[dict(type='text',title=t,text='本条为合成的排版示例。',evidence=['record']) for t in ('规则甲','规则乙','规则丙')]
    seq.extend([
        dict(type='section',title='读数',evidence=[]),
        dict(type='table',headers=['类型','数据','空白列'],rows=[['甲','812',''],['乙','',''],['丙','7','']],evidence=['data']),
        dict(type='chart',height=148,evidence=['record'],panels=[
            dict(kind='range',title='端点间距',labels=['正向测量名称','反向测量名称','量程'],values=[[12.3456,99999],[99999,1250],[1,999999]],series=['前','后'],focus=[1]),
            dict(kind='scatter',title='双轴刻度',labels=['观测'],values=[[51,1]],x=[50.0,51.5,53.0],y=[0.0,1.0,2.0])])])
    data['modules']=[dict(title=long_title,blocks=seq)]
    folder,checks=render('layout-edges',data)
    record('layout-edges-pdf',pdf_checks_pass(checks))
    with pymupdf.open(folder/'report.pdf') as doc:
        page=doc[0]
        text=page.get_text()
        spans=[s for b in page.get_text('dict')['blocks'] for ln in b.get('lines',[]) for s in ln['spans']]
        def find(t):
            return next(s['bbox'] for s in spans if s['text'].strip()==t)
        record('consecutive-list-sources',text.split('1.1 读数')[0].count('来源')==1 and all(t in text for t in ('规则甲','规则乙','规则丙')))
        short=next((s for s in spans if s['text'].endswith('…')),None)
        record('guide-label-space',short and short['bbox'][2]+7<=find('01')[0] and long_title in doc.get_toc()[0][1] and len(page.get_links())>=2)
        record('range-endpoint-space',find('正向测量名称')[2]+5<=find('12.3456')[0] and find('反向测量名称')[2]+5<=find('1250')[0])
        record('missing-numeric-alignment',abs(find('812')[2]-find('7')[2])<.2 and abs(find('数据')[2]-find('812')[2])<.2)
        record('empty-column-left',abs(find('空白列')[0]-(56.7+(595.28-2*56.7)*2/3+6))<.3)
        record('scatter-tick-format',all(t in [s['text'].strip() for s in spans] for t in ('50','51.5','53')) and '50.0' not in text)
    # Deliberate forced breaks should be reported, unlike ordinary automatic wrapping.
    data['metadata']['guide']=False
    data['modules']=[dict(title='标点负例',blocks=[dict(type='text',text=chr(10).join(ch+'显式换行' for ch in chars),evidence=['record'])])]
    _,bad=render('punctuation-negative',data)
    record('leading-punctuation-rejected',not pdf_checks_pass(bad) and set(chars)=={row[1].strip()[0] for row in bad['leading_punctuation']})

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--work-dir',type=Path,required=True);a=ap.parse_args()
    if a.work_dir.exists():raise SystemExit('work-dir must be new')
    a.work_dir.mkdir(parents=True);tests=[]
    for name in ['short-functional','long-performance','incomplete','conflicting','case-evidence']:
        out=a.work_dir/name;r=run(ROOT/'examples'/name/'input.json',out);v=json.loads((out/'validation.json').read_text(encoding='utf-8'));ok=(r.returncode!=0 and not (out/'report.pdf').exists()) if name=='conflicting' else (r.returncode==0 and (out/'report.pdf').exists())
        if name=='incomplete':ok &= v['assessment']=='待定'
        if name in ('case-evidence','short-functional'):ok &= v['assessment']=='不通过' and '失败' in (out/'report.md').read_text(encoding='utf-8')
        if name=='long-performance' and ok:ok &= v['metrics']['perf'][0]['p95_ms']==120 and json.loads((out/'layout.json').read_text(encoding='utf-8'))['pages']>1
        tests.append(dict(name=name,passed=bool(ok),returncode=r.returncode,stderr=r.stderr))
        if name!='conflicting' and r.returncode==0:
            rr=run(out/'source-input.json',a.work_dir/(name+'-rerun'));tests.append(dict(name=name+'-portable-rerun',passed=rr.returncode==0,stderr=rr.stderr))
            protected=run(out/'source-input.json',out);tests.append(dict(name=name+'-overwrite-protection',passed=protected.returncode!=0))
            checks=json.loads((out/'checks.json').read_text(encoding='utf-8'));tests.append(dict(name=name+'-pdf-checks',passed=pdf_checks_pass(checks)))
    base=json.loads((ROOT/'examples/short-functional/input.json').read_text(encoding='utf-8'))
    for name,mutate in [('unknown-source',lambda d:d['modules'][0]['blocks'][0]['evidence'].append('unknown')),('duplicate-source',lambda d:d['sources'].append(copy.deepcopy(d['sources'][0]))),('version-conflict',lambda d:d['sources'][0].update(version='different')),('invalid-log-range',lambda d:d.update(cases=[dict(id='X',source='record',input='x',expected='x',actual='x',status='pass',logs=[dict(source='record',start=1,end=10000)])]))]:
        d=copy.deepcopy(base)
        for s in d['sources']:s['path']=str((ROOT/'examples/short-functional'/s['path']).resolve())
        for ds in d['datasets']:ds['path']=str((ROOT/'examples/short-functional'/ds['path']).resolve())
        mutate(d);p=a.work_dir/(name+'.json');p.write_text(json.dumps(d,ensure_ascii=False),encoding='utf-8');r=run(p,a.work_dir/name);tests.append(dict(name=name,passed=r.returncode!=0 and not (a.work_dir/name/'report.pdf').exists()))
    # A separate synthetic illustration exercises rules, layout binding and non-lossy formatting.
    import pymupdf
    layout_input=copy.deepcopy(base)
    for s in layout_input['sources']:
        s['path']=str((ROOT/'examples/short-functional'/s['path']).resolve())
    for ds in layout_input['datasets']:
        ds['path']=str((ROOT/'examples/short-functional'/ds['path']).resolve())
    layout_input['metadata'].pop('kpis',None)
    blocks=[dict(type='text',title='计算口径',text='合成排版数据，仅供演示。',evidence=['record']),
            dict(type='section',title='条件对照',evidence=[]),
            dict(type='chart',section_title='条件对照',evidence=['record'],panels=[
                dict(kind='lines',title='三组计数',labels=['A','B','C'],series=['首次','复测','末次'],values=[[2,2,1],[2,2,0],[1,2,2]],y=[0,1,2])]),
            dict(type='table',headers=['编号','耗时（s）','数量（张）'],rows=[['001','1.2','3'],['002','1.28','4']],evidence=['record'])]
    layout_input['modules']=[dict(title='合成图表',blocks=blocks)]
    inp=a.work_dir/'style.json'
    inp.write_text(json.dumps(layout_input,ensure_ascii=False),encoding='utf8')
    folder=a.work_dir/'style'
    result=run(inp,folder)
    if result.returncode:raise RuntimeError(result.stderr)
    tests.append(dict(name='style-pdf-checks',passed=pdf_checks_pass(json.loads((folder/'checks.json').read_text(encoding='utf8')))))
    with pymupdf.open(folder/'report.pdf') as doc:
        page=doc[0]
        spans=[s for block in page.get_text('dict')['blocks'] for line in block.get('lines',[]) for s in line['spans']]
        tests.append(dict(name='plain-bold-list',passed=any(s['text']=='计算口径' and 'Bold' in s['font'] for s in spans)))
        tests.append(dict(name='distinguishable-line-series',passed=len({e['color'] for e in page.get_drawings() if e['type']=='s' and e['width']>=1})>=3))
        md=(folder/'report.md').read_text(encoding='utf8')
        tests.append(dict(name='unit-and-decimal-display',passed=all(t in page.get_text() and t in md for t in ('耗时 (s)','数量 (张)','001','1.20','1.28'))))
    blocks[1],blocks[2]=blocks[2],blocks[1]
    inp.write_text(json.dumps(layout_input,ensure_ascii=False),encoding='utf8')
    bad=a.work_dir/'misplaced-figure'
    failed=run(inp,bad)
    issues=json.loads((bad/'validation.json').read_text(encoding='utf8'))['errors']
    tests.append(dict(name='misplaced-figure-rejected',passed=failed.returncode!=0 and any('图表未放在所属小节' in e for e in issues) and not (bad/'report.pdf').exists()))
    check_layout_edges(layout_input,a.work_dir,tests)
    # Independent extraction/copy run: no caller paths in executable assets.
    extracted=a.work_dir/'extracted'/'test-report'
    archive=a.work_dir/'skill.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for p in ROOT.rglob('*'):
            if p.is_file() and 'samples' not in p.parts and '__pycache__' not in p.parts:z.write(p,Path('test-report')/p.relative_to(ROOT))
    with zipfile.ZipFile(archive) as z:z.extractall(a.work_dir/'extracted')
    r=subprocess.run([sys.executable,str(extracted/'scripts/run_report.py'),str(extracted/'examples/short-functional/input.json'),'--out-dir',str(a.work_dir/'extracted-output')],capture_output=True,text=True,encoding='utf-8',errors='replace');tests.append(dict(name='independent-unzip-run',passed=r.returncode==0,stderr=r.stderr))
    result=dict(tests=tests,passed=all(t['passed'] for t in tests),visual_review='not performed by this script',synthetic_examples=True)
    (a.work_dir/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(result,ensure_ascii=False,indent=2));return 0 if result['passed'] else 1
if __name__=='__main__':sys.exit(main())
