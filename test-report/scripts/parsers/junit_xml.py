from xml.etree import ElementTree as ET
from common import options,source,emit

def main():
    ap=options('Convert JUnit XML testcases from pytest or Java.')
    a=ap.parse_args()
    raw=a.path.read_bytes()
    if b'<!DOCTYPE' in raw.replace(b'\0',b'').upper():ap.error('DTD not supported')
    root=ET.fromstring(raw)
    for x in root.iter():x.tag=x.tag.rsplit('}',1)[-1]
    cases=[];seen=set()
    en=a.lang=='en'
    def walk(node,suite=''):
        if node.tag=='testsuite':suite=node.get('name') or suite
        if node.tag=='testcase':
            name=node.get('name')
            if not name:ap.error('Missing test name')
            cid='::'.join(filter(None,[node.get('classname') or suite,name]))
            if cid in seen:ap.error('Ambiguous duplicated case '+cid)
            seen.add(cid)
            problem=next((node.find(t) for t in ('error','failure','skipped') if node.find(t) is not None),None)
            state='pass'
            actual='Passed' if en else '通过'
            if problem is not None:
                state='blocked' if problem.tag=='skipped' else 'fail'
                actual=problem.get('message') or (problem.text or '').strip() or problem.tag
                if len(actual)>280:actual=actual[:279]+'…'
            cases.append(dict(id=cid,source='junit',input=name,expected='Test passes' if en else '测试通过',actual=actual,status=state))
        for child in node:walk(child,suite)
    walk(root)
    if not cases:ap.error('No JUnit testcases')
    emit(a,[source(a,a.path,'junit')],cases=cases)
if __name__=='__main__':main()

