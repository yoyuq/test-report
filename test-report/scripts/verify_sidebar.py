"""Exercise navigation across actual rendered pages, including continuation pages."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import pymupdf as fitz
from sidebar import plan_sidebar

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--work-dir', type=Path, required=True)
    args = ap.parse_args()
    args.work_dir.mkdir(parents=True, exist_ok=False)
    record = args.work_dir / 'record.txt'
    record.write_text('合成排版回归资料，不代表真实测试。', encoding='utf-8')
    text = lambda value: dict(type='text', text=value, evidence=['record'])
    section = lambda title: dict(type='section', title=title, evidence=[])
    # Content markers independently identify which section's body is on each page.
    # Long paragraphs split naturally, so continued pages need no repeated heading.
    repeated = lambda marker: (marker + ' 合成排版记录，用于核对跨页内容与目录定位。') * 95
    data = dict(metadata=dict(title='目录分页与加粗验证', project='sidebar-regression',
                              version='1.0', date='2026-11-16', example=True),
                sources=[dict(id='record', path='record.txt')], datasets=[], criteria=[],
                modules=[dict(title='功能验证与较长的验收范围说明', blocks=[
                    section('正常流程'), text(repeated('ALPHA')),
                    section('异常输入'), text(repeated('BETA'))]),
                    dict(title='结果核对', blocks=[text('GAMMA 合成核对内容。')]),
                    dict(title='结论', blocks=[text('DELTA 缺少验收标准，结论待定。')])])
    inp = args.work_dir / 'input.json'
    inp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    output = args.work_dir / 'report'
    result = subprocess.run([sys.executable, str(ROOT / 'scripts/run_report.py'),
                             str(inp), '--legacy-sidebar', '--out-dir', str(output)], capture_output=True,
                            text=True, encoding='utf-8', errors='replace')
    tests = [dict(name='generate-hierarchical-report', passed=result.returncode == 0,
                  stderr=result.stderr)]
    if result.returncode == 0:
        layout = json.loads((output / 'layout.json').read_text(encoding='utf-8'))
        checks = json.loads((output / 'checks.json').read_text(encoding='utf-8'))
        pdf = fitz.open(output / 'report.pdf')
        labels = [e['label'] for e in layout['navigation']]
        expected_by_marker = {'ALPHA': {0, 1}, 'BETA': {0, 2}, 'GAMMA': {3}, 'DELTA': {4}}
        expected_by_heading = {labels[0]: {0}, labels[1]: {0, 1}, labels[2]: {0, 2},
                               labels[3]: {3}, labels[4]: {4}}
        continuation = False
        shared_page = False
        for n, page in enumerate(pdf, 1):
            body = page.get_text(clip=fitz.Rect(164, 45, 566, 800))
            expected = set()
            for marker, indices in expected_by_marker.items():
                if marker in body:
                    expected.update(indices)
                    if labels[max(indices)] not in body:
                        continuation = True
            for heading, indices in expected_by_heading.items():
                if heading in body:
                    expected.update(indices)
            actual = set(layout['page_active_navigation'][str(n)])
            tests.append(dict(name=f'page-{n}-content-matches-active-titles',
                              passed=actual == expected, expected=sorted(expected), actual=sorted(actual)))
            shared_page |= 3 in expected and 4 in expected
        tests.extend([dict(name='continuation-without-heading-exercised', passed=continuation),
                      dict(name='multiple-modules-on-one-page-exercised', passed=shared_page),
                      dict(name='saved-pdf-bold-and-normal-fonts', passed=checks['sidebar']),
                      dict(name='long-title-wraps-without-truncation', passed=len(layout['sidebar_rows'][0]['lines']) > 1),
                      dict(name='links-still-match-final-pages', passed=checks['links'])])
        rows = layout['sidebar_rows']
        tests.append(dict(name='directory-top-aligned', passed=rows[0]['top']==60))
        tests.append(dict(name='sparse-directory-more-readable-spacing', passed=
                          all(b['baseline']-a['baseline']>=26 for a,b in zip(rows,rows[1:]))))
        # Dense navigation must stay readable/in-bounds and fail clearly on overflow.
        font = fitz.Font(fontfile=str(ROOT / 'assets/fonts/NotoSansSC-Bold.ttf'))
        dense = [dict(label=f'{i+1}. 检查项', page=i//5+1, level=0) for i in range(22)]
        planned = plan_sidebar(dense, font)
        tests.append(dict(name='dense-directory-fits-with-readable-size', passed=
                          planned[0]['top']>=60 and planned[-1]['bottom']<=776.01
                          and all(r['size']>=8.5 for r in planned)
                          and all(a['bottom']<b['top'] for a,b in zip(planned,planned[1:]))))
        try:
            plan_sidebar(dense * 3, font)
            rejected = False
        except ValueError:
            rejected = True
        tests.append(dict(name='overfull-directory-rejected', passed=rejected))
        pdf.close()
    summary = dict(passed=all(t['passed'] for t in tests), tests=tests,
                   synthetic_examples=True, visual_review='pending')
    (args.work_dir/'verification.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
