"""Offline tests. Invoke from any directory with Python 3.10+."""
import copy, hashlib, subprocess, sys, tempfile, unittest
from pathlib import Path
import pymupdf
from run_report import validate,read,dump
from metrics import compare
from verify_examples import pdf_checks_pass

ROOT=Path(__file__).resolve().parents[1]
D=ROOT/'examples/delta'

class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.work=Path(cls.tmp.name)
        cls.new=read(D/'current.json')
        cls.old=read(D/'previous.json')
        cls.out=cls.work/'output'
        cls.call('run_report.py',D/'current.json','--baseline',D/'previous.json','--out-dir',cls.out,'--theme','forest','--lang','en')
        cls.delta=read(cls.out/'delta.json')

    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()

    @classmethod
    def call(cls,script,*args,fail=False):
        p=subprocess.run([sys.executable,str(ROOT/'scripts'/script),*map(str,args)],capture_output=True,encoding='utf8',errors='replace')
        if bool(p.returncode)!=fail:raise AssertionError(p.stderr or p.stdout or 'Unexpected exit status')

    def check(self,doc):return validate(doc,D)[0]

    def test_signed_deltas(self):
        x=self.delta['metrics']
        self.assertEqual([(r['change'],r['trend']) for r in x],[(10,'better'),(-2,'worse'),(8,'better'),(3,'better'),(-.8,'better'),(.7,'worse')])

    def test_threshold_changes(self):
        self.assertEqual([x.get('transition') for x in self.delta['metrics']],['met',None,'met',None,'met','missed'])
        doc=copy.deepcopy(self.old)
        doc['criteria'][0]['value']=85
        changed=compare(doc,self.check(doc),self.new,self.check(self.new))
        self.assertNotIn('transition',changed['metrics'][0])

    def test_case_transitions(self):
        self.assertEqual(self.delta['fixed'],['C01'])
        self.assertEqual(self.delta['new_failures'],['C02'])

    def test_en_pdf(self):
        self.assertTrue(pdf_checks_pass(read(self.out/'checks.json')))
        with pymupdf.open(self.out/'report.pdf') as doc:
            text=' '.join(p.get_text() for p in doc)
            for k in ('Page 1 /','Section 1','Sources','Fixed 1','New failures 1','Baseline','Current','Pass','Fail','+10 pp'):
                self.assertIn(k,text)
            self.assertNotRegex(text,r'[\u4e00-\u9fff]')
            colors={s['color'] for b in doc[0].get_text('dict')['blocks'] for l in b.get('lines',[]) for s in l['spans']}
            self.assertTrue({0x144D40,0x15803D,0xB91C1C}<=colors)

    def test_replay(self):
        out=self.work/'replay'
        self.call('run_report.py',self.out/'source-input.json','--out-dir',out)
        self.assertEqual(self.delta,read(out/'delta.json'))
        for folder in (out,out/'baseline'):
            for e in read(folder/'evidence-index.json'):
                self.assertEqual(e['sha256'],hashlib.sha256((folder/e['path']).read_bytes()).hexdigest())

    def test_bounds(self):
        doc=copy.deepcopy(self.new)
        c=doc['criteria'][0]
        for op,passed in [('<',False),('<=',True),('>',False),('>=',True)]:
            c.update(op=op,value=94)
            result=self.check(doc)
            self.assertFalse(result['errors'])
            self.assertIs(result['evaluations'][0]['passed'],passed)

    def test_bad_definitions(self):
        for obj,patch in [('criteria',dict(metric='missing')),('criteria',dict(unit='ratio')),('criteria',dict(op='==')),
                          ('sources',dict(sha256='0'*64)),('datasets',dict(unit='ms'))]:
            doc=copy.deepcopy(self.new)
            doc[obj][0].update(patch)
            self.assertTrue(self.check(doc)['errors'])

    def test_definition_change(self):
        doc=copy.deepcopy(self.old)
        doc['datasets'][0]['metrics'][0]['scale']=1
        d=compare(doc,self.check(doc),self.new,self.check(self.new))
        self.assertIsNone(d['metrics'][0]['change'])
        self.assertEqual(d['metrics'][0]['status'],'incompatible')

    def test_unmatched(self):
        prev=self.check(self.old)
        prev['metrics']['edge'][0]['id']='Removed'
        d=compare(self.old,prev,self.new,self.check(self.new))
        self.assertEqual(sum(x['change'] is None for x in d['metrics']),6)

    def test_malformed_csv(self):
        doc=copy.deepcopy(self.new)
        f=self.work/'invalid.csv'
        for k in ('datasets','sources'):doc[k][0]['path']=str(f)
        for line in ('A,8,0,24,1','A,8,9,inf,1','A,8,9,,1','A,8,9,2,1\nA,2,9,3,1'):
            f.write_text('model,hits,total,FPS,power\n'+line,encoding='utf8')
            self.assertTrue(self.check(doc)['errors'])

    def test_custom_theme(self):
        theme=self.work/'custom.json';out=self.work/'branded'
        dump(theme,dict(primary='#731A45'))
        self.call('run_report.py',D/'current.json','--out-dir',out,'--theme',theme)
        self.assertEqual(read(out/'theme.json'),read(theme))
        self.assertTrue(pdf_checks_pass(read(out/'checks.json')))
        dump(theme,dict(primary='red'))
        self.call('run_report.py',D/'current.json','--out-dir',self.work/'bad-theme','--theme',theme,fail=True)

    def test_junit(self):
        path=self.work/'cases.xml'
        path.write_text('<testsuites xmlns="urn:tests"><testsuite name="smoke">'+''.join(f'<testcase name="C{i}">{t}</testcase>' for i,t in enumerate(['','<failure/>','<skipped/>','<error/>']))+'</testsuite></testsuites>',encoding='utf8')
        target=self.work/'cases.json'
        self.call('parsers/junit_xml.py',path,'--out',target,'--lang','en')
        val=validate(read(target),self.work)[0]
        self.assertFalse(val['errors'])
        self.assertEqual(val['case_results'],{'fail':2,'blocked':1,'pass':1})
        self.assertEqual(val['assessment'],'待定')

    def test_unit_syntax(self):
        for arg in ('latency','latency=','=ms','latency=  '):
            p=subprocess.run([sys.executable,str(ROOT/'scripts/parsers/csv_summary.py'),str(D/'current.csv'),
                '--unit',arg,'--out',str(self.work/'bad-unit.json')],capture_output=True)
            self.assertEqual(p.returncode,2)
            self.assertIn(b'COLUMN=UNIT',p.stderr)
            self.assertNotIn(b'Traceback',p.stderr)

    def test_unit_headers(self):
        f=self.work/'cn.csv'
        f.write_text('id,延迟（ms）,Rate (%),Power[W]\nA,10,45,5\n',encoding='utf8')
        out=self.work/'cn.json'
        self.call('parsers/csv_summary.py',f,'--out',out)
        self.assertEqual([(m['metric'],m['unit']) for m in read(out)['datasets'][0]['metrics']],
                         [('延迟','ms'),('Rate','%'),('Power','W')])

    def test_unit_and_prose(self):
        self.assertIn('| Recall | % |',(self.out/'report.md').read_text('utf8'))
        with pymupdf.open(self.out/'report.pdf') as doc:
            self.assertIn('%',doc[0].get_text().splitlines())
        doc=copy.deepcopy(self.new)
        for k in ('datasets','sources'):
            for s in doc[k]:s['path']=str(D/s['path'])
        doc['modules'][0]['blocks'].insert(0,dict(type='text',text='% wrong',evidence=[]))
        dump(self.work/'punct.json',doc)
        self.call('run_report.py',self.work/'punct.json','--out-dir',self.work/'punct')
        self.assertEqual(read(self.work/'punct/checks.json')['leading_punctuation'],[[1,'% wrong']])

    def test_support_colors(self):
        import ui
        f=self.work/'warm.json'
        dump(f,{'primary':'#663300','connector':'#774422'})
        try:
            for name in ('graphite','forest',str(f)):
                ui.configure('zh',name)
                for key,(old,neutral) in ui.SUPPORT.items():
                    self.assertEqual(ui.colors[old],'#774422' if name==str(f) and key=='connector' else neutral)
        finally:ui.configure('zh','slate')

    def test_csv_import(self):
        target=self.work/'bench.json'
        self.call('parsers/csv_summary.py',D/'current.csv','--unit','power=W','--out',target)
        d=read(target)
        self.assertEqual(d['datasets'][0]['metrics'][-1]['unit'],'W')
        self.assertFalse(validate(d,self.work)[0]['errors'])
        d['criteria']=[dict(id='M',source='csv',dataset='measurements',metric='FPS',op='>',value=1)]
        self.assertTrue(validate(d,self.work)[0]['errors'])

    def test_inventory(self):
        target=self.work/'source.json'
        self.call('parsers/init_draft.py',D,'--out',target)
        data=read(target)
        self.assertTrue(data['sources'])
        self.assertFalse(validate(data,self.work)[0]['errors'])
        self.assertTrue(all(len(s['sha256'])==64 for s in data['sources']))

    def test_gallery(self):
        out=self.work/'show'
        self.call('run_report.py',ROOT/'examples/showcase/input.json','--out-dir',out,'--theme','graphite')
        self.assertTrue(pdf_checks_pass(read(out/'checks.json')))
        self.assertEqual(read(out/'layout.json')['pages'],4)

if __name__=='__main__':unittest.main(verbosity=2)

