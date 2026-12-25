#!/usr/bin/env python3
"""Build/validate immutable Good Puzzles v1 packages from original art."""
import argparse, hashlib, io, json, stat, sys, zipfile
from pathlib import Path
from PIL import Image
from jsonschema import Draft202012Validator

ROOT=Path(__file__).resolve().parents[1]
MIB=1024*1024
MODES=['sliding-picture','jigsaw']
LIMITS={'manifest.json':16*1024,'image.jpg':6*MIB,'thumbnail.jpg':512*1024}
META=('id','version','title','altText','category','tags','modes','width','height')
class Invalid(ValueError): pass
def require(ok,msg):
    if not ok: raise Invalid(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def canonical(x): return (json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
def pairs(lst):
    d={}
    for k,v in lst:
        require(k not in d,f'duplicate JSON key: {k}')
        d[k]=v
    return d
def parse(b):
    return json.loads(b.decode('utf-8'),object_pairs_hook=pairs,parse_constant=lambda x: (_ for _ in ()).throw(Invalid(f'invalid numeric constant: {x}')))
def schema(obj,name,root=ROOT):
    sch=parse((root/'schemas'/f'{name}.schema.json').read_bytes())
    Draft202012Validator(sch).validate(obj)
def validate_image(b,thumb=False):
    require(len(b)<=LIMITS['thumbnail.jpg' if thumb else 'image.jpg'],'image byte limit')
    with Image.open(io.BytesIO(b)) as im:
        require(im.format=='JPEG' and im.mode=='RGB','expected RGB JPEG')
        w,h=im.size
        require(w==h and (w==256 if thumb else 512<=w<=2048),'invalid image dimensions')
        require(im.getexif().get(274,1)==1,'noncanonical image orientation')
        im.load()
        return w,h
def thumbnail(b):
    validate_image(b)
    with Image.open(io.BytesIO(b)) as im:
        out=io.BytesIO()
        im.resize((256,256),Image.Resampling.LANCZOS).save(out,'JPEG',quality=88,subsampling=0,optimize=False)
        return out.getvalue()
def pack(m,image,thumb):
    files={'manifest.json':canonical(m),'image.jpg':image,'thumbnail.jpg':thumb}
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_STORED) as z:
        for name,b in sorted(files.items()):
            zi=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
            zi.create_system=3; zi.external_attr=(stat.S_IFREG|0o644)<<16
            z.writestr(zi,b)
    return out.getvalue()
def validate_package(b,root=ROOT,check_thumbnail=True):
    require(0<len(b)<=8*MIB,'package size limit')
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        infos=z.infolist()
        require(len(infos)==3 and {i.filename for i in infos}==set(LIMITS),'wrong/duplicate archive entries')
        require(sum(i.file_size for i in infos)<=7*MIB,'expanded size limit')
        for i in infos:
            require(not(i.flag_bits&1) and i.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED),'encrypted or unsupported compression')
            require(not i.is_dir() and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG),'not a regular file')
            require(i.file_size<=LIMITS[i.filename],'entry size limit')
        data={}
        for i in infos:
            with z.open(i) as f:
                data[i.filename]=f.read(LIMITS[i.filename]+1)
                require(len(data[i.filename])==i.file_size and len(data[i.filename])<=LIMITS[i.filename],'entry size mismatch')
        m=parse(data['manifest.json']); schema(m,'manifest',root)
        image=data['image.jpg']; thumb=data['thumbnail.jpg']
        require(sha(image)==m['imageSha256'] and sha(thumb)==m['thumbnailSha256'],'image hash mismatch')
        require(validate_image(image)==(m['width'],m['height']),'manifest dimensions mismatch')
        validate_image(thumb,True)
        if check_thumbnail: require(thumbnail(image)==thumb,'thumbnail differs from canonical render')
        return m
def package_path(m): return f"packages/{m['id']}/{m['version']}.goodpuzzle"
def entry(m,b):
    return {**{k:m[k] for k in META},'packagePath':package_path(m),'bytes':len(b),'sha256':sha(b)}
def read_limited(p,limit):
    require(p.is_file() and p.stat().st_size<=limit,f'missing or oversized: {p}')
    return p.read_bytes()
def build(root=ROOT):
    entries=[]
    for folder in sorted((root/'art').iterdir()):
        if not folder.is_dir(): continue
        a=parse(read_limited(folder/'puzzle.json',16*1024)); schema(a,'author',root)
        require(a['id']==folder.name,'author id mismatch')
        image=read_limited(folder/'image.jpg',6*MIB); w,h=validate_image(image); thumb=thumbnail(image)
        m={**a,'schemaVersion':1,'modes':MODES,'width':w,'height':h,'imageSha256':sha(image),'thumbnailSha256':sha(thumb)}
        b=pack(m,image,thumb); validate_package(b,root)
        dest=root/package_path(m)
        if dest.exists(): require(dest.read_bytes()==b,f'immutable package changed: {dest}; bump version')
        else: dest.parent.mkdir(parents=True,exist_ok=True); dest.write_bytes(b)
        entries.append(entry(m,b))
    require(bool(entries),'no author images')
    cpath=root/'catalog.json'; old=parse(cpath.read_bytes()) if cpath.exists() else None
    rev=1 if old is None else old['revision']+(old['entries']!=entries)
    catalog={'schemaVersion':1,'revision':rev,'entries':entries}
    schema(catalog,'catalog',root); cpath.write_bytes(canonical(catalog))
    validate(root)
    return catalog
def validate(root=ROOT):
    c=parse(read_limited(root/'catalog.json',2*MIB)); schema(c,'catalog',root)
    ids=[e['id'] for e in c['entries']]
    require(ids==sorted(set(ids)),'duplicate ids or noncanonical order')
    for e in c['entries']:
        require(e['packagePath']==package_path(e),'unexpected package location')
        b=read_limited(root/e['packagePath'],8*MIB)
        require(len(b)==e['bytes'] and sha(b)==e['sha256'],'catalog package hash/length mismatch')
        m=validate_package(b,root)
        require(entry(m,b)==e,'catalog/manifest disagreement')
        print(f"OK {e['id']} {e['version']} {e['bytes']} bytes")
    # Validate retained immutable historical files too.
    for path in sorted((root/'packages').rglob('*.goodpuzzle')):
        m=validate_package(read_limited(path,8*MIB),root)
        require(path.relative_to(root).as_posix()==package_path(m),'historical path mismatch')
    print(f"Validated {len(ids)} catalog entries, revision {c['revision']}")
    return c
def main():
    p=argparse.ArgumentParser(); p.add_argument('command',choices=['build','validate'])
    a=p.parse_args()
    try: (build if a.command=='build' else validate)()
    except Exception as e:
        print(f'Content validation failed: {e}',file=sys.stderr); return 1
    return 0
if __name__=='__main__': raise SystemExit(main())
