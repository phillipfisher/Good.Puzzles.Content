import copy, io, json, shutil, stat, tempfile, unittest, zipfile
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import content as c
from jsonschema import ValidationError

class ContentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=c.parse((c.ROOT/'catalog.json').read_bytes())
        cls.e=cls.catalog['entries'][0]
        cls.b=(c.ROOT/cls.e['packagePath']).read_bytes()
        with zipfile.ZipFile(io.BytesIO(cls.b)) as z: cls.files={x:z.read(x) for x in z.namelist()}
    def alter(self,files,duplicate=False,symlink=False):
        out=io.BytesIO()
        with zipfile.ZipFile(out,'w') as z:
            for name,data in files.items():
                i=zipfile.ZipInfo(name)
                if symlink and name=='image.jpg': i.create_system=3; i.external_attr=(stat.S_IFLNK|0o777)<<16
                z.writestr(i,data)
            if duplicate:
                import warnings
                with warnings.catch_warnings():
                    warnings.simplefilter('ignore')
                    z.writestr('image.jpg',b'bad')
        return out.getvalue()
    def test_catalog_all(self):
        self.assertEqual(len(c.validate()['entries']),6)
    def test_deterministic_pack(self):
        m=c.parse(self.files['manifest.json'])
        self.assertEqual(c.pack(m,self.files['image.jpg'],self.files['thumbnail.jpg']),self.b)
    def test_catalog_mismatch(self):
        with tempfile.TemporaryDirectory() as t:
            r=Path(t); shutil.copytree(c.ROOT/'schemas',r/'schemas'); shutil.copytree(c.ROOT/'packages',r/'packages')
            cat=copy.deepcopy(self.catalog);cat['entries'][0]['title']='Not the name'
            (r/'catalog.json').write_bytes(c.canonical(cat))
            with self.assertRaises(c.Invalid): c.validate(r)
    def test_bad_image_hash(self):
        f=dict(self.files);f['image.jpg']=f['image.jpg'][:-1]
        with self.assertRaises(c.Invalid): c.validate_package(self.alter(f))
    def test_bad_thumb_hash(self):
        f=dict(self.files);f['thumbnail.jpg']=b'no'
        with self.assertRaises(c.Invalid): c.validate_package(self.alter(f))
    def test_wrong_version(self):
        f=dict(self.files); m=c.parse(f['manifest.json']);m['schemaVersion']=2;f['manifest.json']=c.canonical(m)
        with self.assertRaises(ValidationError): c.validate_package(self.alter(f))
    def test_invalid_id(self):
        f=dict(self.files);m=c.parse(f['manifest.json']);m['id']='../picture';f['manifest.json']=c.canonical(m)
        with self.assertRaises(ValidationError): c.validate_package(self.alter(f))
    def test_duplicate_entry(self):
        with self.assertRaises(c.Invalid): c.validate_package(self.alter(self.files,duplicate=True))
    def test_path_traversal(self):
        f=dict(self.files);f['../image.jpg']=f.pop('image.jpg')
        with self.assertRaises(c.Invalid): c.validate_package(self.alter(f))
    def test_symlink(self):
        with self.assertRaises(c.Invalid): c.validate_package(self.alter(self.files,symlink=True))
    def test_oversize(self):
        f=dict(self.files);f['manifest.json']=b'x'*16385
        with self.assertRaises(c.Invalid): c.validate_package(self.alter(f))
    def test_duplicate_json_key(self):
        with self.assertRaises(c.Invalid): c.parse(b'{"id":"one","id":"two"}')
    def test_dimension_mismatch(self):
        f=dict(self.files);m=c.parse(f['manifest.json']);m['width']=512;f['manifest.json']=c.canonical(m)
        with self.assertRaises(c.Invalid): c.validate_package(self.alter(f))
    def test_missing_member(self):
        f=dict(self.files);f.pop('thumbnail.jpg')
        with self.assertRaises(c.Invalid): c.validate_package(self.alter(f))
    def test_schema_unknown_property(self):
        m=c.parse(self.files['manifest.json']);m['script']='no'
        with self.assertRaises(ValidationError): c.schema(m,'manifest')
    def test_bad_catalog_path(self):
        with tempfile.TemporaryDirectory() as t:
            r=Path(t);shutil.copytree(c.ROOT/'schemas',r/'schemas')
            cat=copy.deepcopy(self.catalog);cat['entries'][0]['packagePath']='packages/something/1.0.0.goodpuzzle';(r/'catalog.json').write_bytes(c.canonical(cat))
            with self.assertRaises(c.Invalid): c.validate(r)
    def test_duplicate_catalog_id(self):
        with tempfile.TemporaryDirectory() as t:
            r=Path(t);shutil.copytree(c.ROOT/'schemas',r/'schemas')
            cat=copy.deepcopy(self.catalog);cat['entries'].insert(0,cat['entries'][0]);(r/'catalog.json').write_bytes(c.canonical(cat))
            with self.assertRaises(c.Invalid): c.validate(r)
    def test_immutable_rebuild(self):
        with tempfile.TemporaryDirectory() as t:
            r=Path(t)
            for folder in ['schemas','art','packages']: shutil.copytree(c.ROOT/folder,r/folder)
            shutil.copy(c.ROOT/'catalog.json',r/'catalog.json')
            self.assertEqual(c.build(r),self.catalog)
            a=r/'art'/self.e['id']/'puzzle.json';obj=c.parse(a.read_bytes());obj['title']='Different title';a.write_bytes(c.canonical(obj))
            with self.assertRaises(c.Invalid): c.build(r)
if __name__=='__main__': unittest.main()
