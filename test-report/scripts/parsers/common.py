"""Standard-library draft helpers. No network calls, no inferred acceptance criteria."""
import argparse, datetime, hashlib, json, os
from pathlib import Path

def options(description):
    ap=argparse.ArgumentParser(description=description)
    ap.add_argument('path',type=Path)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--project',default='Draft')
    ap.add_argument('--version',default='draft')
    ap.add_argument('--lang',choices=['zh','en'],default='zh')
    return ap

def source(a,p,sid):
    h=hashlib.sha256()
    with p.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
    try:path=Path(os.path.relpath(p.resolve(),a.out.resolve().parent)).as_posix()
    except ValueError:path=p.resolve().as_posix()
    return dict(id=sid,path=path,sha256=h.hexdigest())

def emit(a,sources,datasets=None,cases=None):
    en=a.lang=='en'
    if not sources:raise ValueError('No supported files')
    blocks=[dict(type='assessment',evidence=[])]
    if datasets:blocks.append(dict(type='results',evidence=[d['source'] for d in datasets]))
    if cases:blocks.append(dict(type='cases',evidence=[]))
    if not cases and not datasets:
        blocks.append(dict(type='text',text='Review the evidence before drawing conclusions.' if en else '待核对来源并补充结论。',evidence=[]))
    doc=dict(metadata=dict(title='Test report draft' if en else '测试报告草稿',project=a.project,
             version=a.version,date=datetime.date.today().isoformat(),example=False),
             sources=sources,datasets=datasets or [],cases=cases or [],criteria=[],render=dict(lang=a.lang),
             modules=[dict(title='Results' if en else '测试结果',blocks=blocks)])
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open('x',encoding='utf8') as stream:
        json.dump(doc,stream,ensure_ascii=False,indent=2)
    print(a.out)

