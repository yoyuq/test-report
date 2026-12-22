"""Deterministic numeric evaluation and comparison of two independently checked runs."""
import csv
import math
import operator
from decimal import Decimal

OPS = {'<':operator.lt, '<=':operator.le, '>':operator.gt, '>=':operator.ge}
LOAD = [dict(metric='error_rate', unit='ratio', direction='lower'),
        dict(metric='p95_ms', unit='ms', direction='lower')]

def finite(v):
    n = float(v)
    if not math.isfinite(n):
        raise ValueError('nonfinite value')
    return n

def specs(d):
    return d.get('metrics', LOAD)

def parse_row(row, d, rid):
    if 'metrics' not in d:
        n, f = int(row['total']), int(row['failed'])
        v = finite(finite(row['p95']) * (1000 if d['unit']=='s' else 1))
        target, actual = finite(row['target_load']), finite(row['actual_load'])
        if not 0 <= f <= n or n <= 0 or min(v,target,actual)<0:
            raise ValueError('invalid denominator/count/value')
        return dict(id=rid,total=n,failed=f,error_rate=f/n,p95_ms=v,
                    target_load=target,actual_load=actual,p95_origin='source aggregate')
    values = {}
    for spec in specs(d):
        key = spec['metric']
        if 'numerator' in spec:
            a,b = (finite(row[spec[k]]) for k in ('numerator','denominator'))
            if b <= 0:
                raise ValueError(key+' denominator must be positive')
            value = Decimal(str(a))*Decimal(str(spec.get('scale',1)))/Decimal(str(b))
        else:
            value = row[spec.get('column',key)]
        values[key] = finite(value)
    return dict(id=rid,values=values)

def evaluate(data, files, base, errors, missing, metrics, rows, ref):
    definitions = {}
    for d in data['datasets']:
        did = d['id']
        ref(d['source'])
        path = (base/d['path']).resolve()
        if path != files.get(d['source']):
            errors.append('dataset/source path conflict '+did)
        definitions[did] = {s['metric']:s for s in specs(d)}
        if len(definitions[did]) != len(specs(d)):
            errors.append('duplicate metric '+did)
        if not path.is_file():
            missing.append('数据集缺失: '+did)
            continue
        try:
            with path.open(encoding='utf-8-sig', newline='') as stream:
                reader = csv.DictReader(stream)
                headers = reader.fieldnames or []
                if len(set(headers))!=len(headers) or any(not c.strip() for c in headers):
                    raise ValueError('duplicate/empty column')
                rr = list(reader)
            if not rr:
                raise ValueError('empty dataset')
            seen, result = set(), []
            for row in rr:
                if None in row or None in row.values():
                    raise ValueError('ragged CSV')
                rid = row[d.get('id_column','id')].strip()
                if not rid or rid in seen:
                    raise ValueError('duplicate/empty row ID')
                seen.add(rid)
                result.append(parse_row(row,d,rid))
            metrics[did], rows[did] = result, rr
        except (ValueError, KeyError, ArithmeticError, csv.Error) as exc:
            errors.append(f'{did}: {exc}')
    evaluations = []
    sources = {d['id']:d['source'] for d in data['datasets']}
    for c in data['criteria']:
        ref(c['source'])
        did, key = c['dataset'], c['metric']
        if did not in definitions or key not in definitions[did]:
            errors.append('unknown criterion dataset or metric '+did+'/'+key)
            continue
        unit = definitions[did][key]['unit']
        if unit=='unknown' or c.get('unit',unit) != unit:
            errors.append('criterion unit mismatch '+c['id'])
        if not math.isfinite(c['value']) or (any('metrics' not in d and d['id']==did for d in data['datasets']) and c['value']<0):
            errors.append('invalid threshold '+c['id'])
        if c['source'] not in files or not files[c['source']].is_file():
            continue
        for r in metrics.get(did,[]):
            actual = r.get('values',r)[key]
            evaluations.append(dict(criterion=c['id'],row=r['id'],dataset=did,metric=key,
                unit=unit,actual=actual,op=c['op'],threshold=c['value'],source=c['source'],measurement_source=sources[did],
                passed=OPS[c['op']](actual,c['value'])))
    return evaluations

def points(data, val):
    for d in data['datasets']:
        for spec in specs(d):
            k = spec['metric']
            ops = {c['op'][0] for c in data['criteria'] if c['dataset']==d['id'] and c['metric']==k}
            sense = spec.get('direction', 'higher' if ops=={'>'} else 'lower' if ops=={'<'} else 'neutral')
            for r in val['metrics'].get(d['id'],[]):
                yield (d['id'],r['id'],k), (r.get('values',r)[k], spec['unit'], sense,
                    ('preset',k) if 'metrics' not in d else
                    ('ratio',spec['numerator'],spec['denominator'],spec.get('scale',1)) if 'numerator' in spec
                    else ('column',spec.get('column',k)),d['source'])

def compare(old, prev, data, val):
    a,b = [{c['id']:c['status'] for c in x.get('cases',[])} for x in (old,data)]
    events = [dict(id=k,baseline=a.get(k),current=b.get(k)) for k in sorted(a.keys()|b.keys())]
    result = dict(baseline=old['metadata']['version'],current=data['metadata']['version'],
        fixed=[k for k in b if a.get(k)=='fail' and b[k]=='pass'],
        new_failures=[k for k in b if a.get(k)!='fail' and b[k]=='fail'],
        removed_cases=sorted(a.keys()-b.keys()),added_cases=sorted(b.keys()-a.keys()),
        cases=events,metrics=[],baseline_missing=prev['missing'],current_missing=val['missing'])
    before, now = dict(points(old,prev)), dict(points(data,val))
    def judgments(doc,validation):
        rows={}
        for c in doc['criteria']:
            rows.setdefault((c['dataset'],c['metric']),[]).append((c['op'],c['value']))
        judged={}
        for e in validation['evaluations']:
            k=(e['dataset'],e['row'],e['metric'])
            judged.setdefault(k,[]).append(e['passed'])
        return {k:(sorted(rows[k[0],k[2]]),all(v)) for k,v in judged.items() if len(v)==len(rows[k[0],k[2]])}
    prior,current=judgments(old,prev),judgments(data,val)
    for key in dict.fromkeys([*now,*before]):
        x,y = before.get(key),now.get(key)
        item = dict(dataset=key[0],row=key[1],metric=key[2],unit=(y or x)[1],
            baseline=x[0] if x else None, baseline_unit=x[1] if x else None,
            current=y[0] if y else None,change=None,trend='neutral',
            baseline_source=x[4] if x else None,source=y[4] if y else None)
        if not x or not y:
            item['status']='no_baseline' if not x else 'no_current'
        elif x[1]=='unknown' or x[1]!=y[1] or x[3]!=y[3]:
            item['status']='incompatible'
        else:
            delta = finite(Decimal(str(y[0]))-Decimal(str(x[0])))
            sense = y[2]
            item.update(status='matched',change=delta,direction=sense)
            if key in prior and key in current and prior[key][0]==current[key][0]:
                item['baseline_passed']=prior[key][1]
                item['current_passed']=current[key][1]
                if prior[key][1]!=current[key][1]:
                    item['transition']='met' if current[key][1] else 'missed'
            if delta and sense!='neutral':
                item['trend']='better' if (delta>0)==(sense=='higher') else 'worse'
        result['metrics'].append(item)
    return result

