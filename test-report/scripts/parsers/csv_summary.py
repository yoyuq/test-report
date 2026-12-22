import csv,math,re
from common import options,source,emit

def main():
    ap=options('Import a CSV with a stable record key and numeric measurements.')
    ap.add_argument('--id-column')
    ap.add_argument('--dataset',default='measurements')
    ap.add_argument('--unit',action='append',default=[],metavar='COLUMN=UNIT')
    ap.add_argument('--preset',choices=['ms','s'],help='Use six-column load preset with this P95 unit')
    a=ap.parse_args()
    src=source(a,a.path,'csv')
    d=dict(id=a.dataset,path=src['path'],source=src['id'])
    with a.path.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        rows=list(reader)
        cols=reader.fieldnames
    if not rows or len(set(cols))!=len(cols) or any(None in r or None in r.values() for r in rows):
        ap.error('Empty CSV, duplicate columns or ragged row')
    key=a.id_column or ('id' if 'id' in cols else cols[0])
    if key not in cols or len({r[key].strip() for r in rows if r[key].strip()})!=len(rows):
        ap.error('Missing or duplicate record key')
    if a.preset:
        if key!='id' or a.unit or not set('id total failed p95 target_load actual_load'.split())<=set(cols):
            ap.error('Load preset requires six standard columns')
        d['unit']=a.preset
    else:
        units={}
        for option in a.unit:
            column,sep,unit=option.rpartition('=')
            column,unit=column.strip(),unit.strip()
            if not sep or not column or not unit:
                ap.error('--unit requires COLUMN=UNIT, e.g. --unit latency=ms')
            if column in units:ap.error('Duplicate --unit column: '+column)
            units[column]=unit
        if set(units)-set(cols) or key in units:ap.error('Unknown measurement column')
        metrics=[]
        for name in cols:
            if name==key:continue
            try:values=[float(r[name]) for r in rows]
            except ValueError:
                if name in units or any(is_number(r[name]) for r in rows):ap.error('Incomplete numeric column: '+name)
                continue
            if not all(map(math.isfinite,values)):ap.error('Nonfinite column '+name)
            match=re.fullmatch(r'(.+?)\s*(?:\(([^()]+)\)|\[([^\[\]]+)\]|（([^（）]+)）)',name.strip())
            metric,unit=name,'unknown'
            if match:
                unit=next(filter(None,match.groups()[1:])).strip() or 'unknown'
                metric=match[1].strip()
            metrics.append(dict(column=name,metric=metric,unit=units.get(name,unit)))
        if not metrics or len({s['metric'] for s in metrics})!=len(metrics):ap.error('No unique numeric metrics')
        d.update(id_column=key,metrics=metrics)
    emit(a,[src],[d])

def is_number(value):
    try:float(value);return True
    except ValueError:return False

if __name__=='__main__':main()

