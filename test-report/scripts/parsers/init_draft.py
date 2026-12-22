from common import options,source,emit

def main():
    ap=options('Inventory evidence under one directory. Review sources before distributing attachments.')
    a=ap.parse_args()
    if not a.path.is_dir():ap.error('Expected evidence directory')
    root=a.path.resolve()
    sources=[]
    for p in sorted(root.rglob('*')):
        if any(part.startswith('.') for part in p.relative_to(root).parts):continue
        if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(root):continue
        if p.suffix.lower() not in {'.txt','.log','.xml','.json','.csv','.png','.jpg','.jpeg','.webp','.pdf'}:continue
        if p.resolve()==a.out.resolve():continue
        sources.append(source(a,p,f'S{len(sources)+1:03}'))
    emit(a,sources)
if __name__=='__main__':main()

