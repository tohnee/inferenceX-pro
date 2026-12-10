"""Create an inventory from Git objects. Run with Python 3.11+ and index-requirements.txt."""
import argparse
from collections import Counter
import hashlib, importlib, json, os, re, subprocess, sys
from pathlib import Path
from tree_sitter import Language, Parser
import yaml
import tomllib
import json5

REPOS = ("InferenceX","agentx-harness","InferenceX-app")
EXT = dict(zip("py pyi ts tsx js jsx mjs cjs sh bash c h cpp cu css sql rs go".split(),
               "python python typescript tsx javascript javascript javascript javascript bash bash c c cpp cpp css sql rust go".split()))
DEF=set("class_definition function_definition function_declaration generator_function_declaration class_declaration abstract_class_declaration interface_declaration type_alias_declaration enum_declaration method_definition method_signature function_signature function_item struct_item trait_item enum_item method_declaration type_spec class_specifier struct_specifier namespace_definition".split())
IMPORT=set("import_statement import_from_statement import_declaration use_declaration preproc_include".split())
parsers={}
def parser(lang):
    if lang not in parsers:
        module=importlib.import_module('tree_sitter_'+('typescript' if lang=='tsx' else lang))
        fun='language_'+lang if lang in ('tsx','typescript') else 'language'
        parsers[lang]=Parser(Language(getattr(module,fun)()))
    return parsers[lang]
def short(s,n=180):return ' '.join(s.split())[:n]
def dec(node):return node.text.decode('utf8','replace') if node else ''
def syntax(raw,lang):
    root=parser(lang).parse(raw).root_node
    stack=[(root,'')]
    symbols=[];imports=[];calls=Counter()
    while stack:
        n,scope=stack.pop()
        name=''
        if n.type in DEF:
            x=n.child_by_field_name('name') or n.child_by_field_name('declarator')
            while x and x.child_by_field_name('declarator'):x=x.child_by_field_name('declarator')
            name=dec(x)
        elif n.type=='variable_declarator' and (not scope or (n.child_by_field_name('value') and n.child_by_field_name('value').type in ('arrow_function','function_expression'))):
            name=dec(n.child_by_field_name('name'))
        elif n.type in IMPORT:
            imports.append(short(dec(n)))
        elif n.type in ('call','call_expression','command'):
            x=n.child_by_field_name('function') or n.child_by_field_name('name')
            k=dec(x) if x and x.end_byte-x.start_byte<120 else ''
            if re.fullmatch(r'[\w.:$-]+',k):calls[k]+=1
        if name:
            scope=scope+'.'+short(name,100) if scope else short(name,100)
            symbols.append([scope,n.type,n.start_point.row+1,n.end_point.row+1])
        stack.extend((c,scope) for c in reversed(n.named_children))
    if lang=='sql':
        for m in re.finditer(rb'(?im)^\s*(create|alter)\s+(?:or replace\s+|unique\s+)?(table|view|index|function|type|materialized view)\s+(?:if (?:not )?exists\s+)?([\w."]+)',raw):
            ln=raw.count(b'\n',0,m.start(1))+1
            symbols.append([m[3].decode(),(m[1]+b' '+m[2]).decode(),ln,ln])
    return dict(parser=lang,status='recovered' if root.has_error else 'parsed',symbols=symbols,imports=list(dict.fromkeys(imports)),frequent_calls=calls.most_common(12))
def role(path,lang,ext):
    p=Path(path);n=p.name;parts=set(p.parts[:-1])
    if parts & {'vendor','vendored','third_party'}:return '第三方'
    if n.endswith('.lock') or n in ('package-lock.json','pnpm-lock.yaml'):return '依赖锁'
    if parts & {'fixtures','testdata','__fixtures__','test_data','goldens'}:return '测试样本'
    if parts & {'tests','test','__tests__','cypress'} or re.search(r'(^test_|_test\.|\.test\.|\.spec\.|^conftest\.)',n):return '测试'
    if path.startswith('.github/'):return '自动化'
    if lang:return '实现'
    if ext in ('md','mdx','rst','mmd','excalidraw','ipynb','tex','html') or n in ('LICENSE','NOTICE','COPYRIGHT'):return '文档'
    if ext in ('yaml','yml','toml','ini','jinja','cfg') or n.startswith(('Dockerfile','Makefile','.')):return '配置与构建'
    if ext in ('csv','jsonl','json','parquet','txt','log','tsv','gz'):return '数据或配置'
    return '资源及其他'
def outline(d,ext,s):
    if not s.strip():
        return
    if ext=='jsonl' or (ext=='json' and d['path'].endswith('c4_test/data.json')):
        try:
            items=[json.loads(l) for l in s.splitlines() if l.strip()]
            d.update(status='structured',items=len(items))
            if items and isinstance(items[0],dict):d['keys']=list(items[0])[:100]
        except ValueError:d['status']='outline_failed'
    elif ext in ('json','yml','yaml','toml'):
        try:
            if ext in ('yml','yaml'):
                nodes=list(yaml.compose_all(s,Loader=yaml.CBaseLoader))
                keys=[];jobs=[]
                for n in nodes:
                    if isinstance(n,yaml.MappingNode):
                        for k,v in n.value:
                            if isinstance(k,yaml.ScalarNode):
                                keys.append(k.value)
                                if k.value=='jobs' and isinstance(v,yaml.MappingNode):jobs.extend(a.value for a,_ in v.value)
                if jobs:d['jobs']=jobs
            else:
                try:x=json.loads(s) if ext=='json' else tomllib.loads(s)
                except json.JSONDecodeError:x=json5.loads(s)
                keys=list(x) if isinstance(x,dict) else []
                if isinstance(x,list):d['items']=len(x)
            d.update(status='structured',key_count=len(keys),keys=[str(k)[:100] for k in keys[:100]])
        except (ValueError,yaml.YAMLError,RecursionError):d['status']='outline_failed'
    elif ext in ('md','mdx','rst'):
        d['headings']=[short(h) for h in re.findall(r'^#{1,3}\s+(.+)',s,re.M)[:50]]
    elif ext in ('csv','tsv'):
        d['first_row']=short(s.partition('\n')[0],240)
def git(folder,*args):
    return subprocess.check_output(['git','-C',str(folder),*args])
def rows(folder,prefix='',expected=None):
    rev=git(folder,'rev-parse','HEAD').decode().strip()
    assert expected is None or expected==rev,(folder,rev,expected)
    url=git(folder,'remote','get-url','origin').decode().strip().removesuffix('.git')
    entries=git(folder,'ls-tree','-rz',rev).split(b'\0')[:-1]
    proc=subprocess.Popen(['git','-C',str(folder),'cat-file','--batch'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    try:
        for entry in entries:
            meta,path=entry.decode().split('\t',1)
            mode,typ,oid=meta.split()
            d=dict(path=prefix+path,owner=prefix.rstrip('/') or '.',origin=url,revision=rev,mode=mode,oid=oid)
            if typ=='commit':
                d.update(role='子模块',status='gitlink')
                yield d
                yield from rows(folder/path,prefix+path+'/',oid)
                continue
            proc.stdin.write(oid.encode()+b'\n');proc.stdin.flush()
            length=int(proc.stdout.readline().split()[-1])
            raw=proc.stdout.read(length)
            assert len(raw)==length and proc.stdout.read(1)==b'\n'
            assert hashlib.sha1(b'blob '+str(length).encode()+b'\0'+raw).hexdigest()==oid
            d.update(bytes=length,sha256=hashlib.sha256(raw).hexdigest())
            ext=Path(path).suffix.lstrip('.').lower();lang=EXT.get(ext)
            if not lang and raw.startswith(b'#!'):
                first=raw[:120].splitlines()[0]
                lang='python' if b'python' in first else 'bash' if re.search(rb'\b(?:ba)?sh\b',first) else None
            d.update(role=role(path,lang,ext),status='text')
            try:s=raw.decode('utf-8') if lang or b'\0' not in raw else None
            except UnicodeError:s=None
            if s is None:d['status']='binary'
            elif mode=='120000':d.update(status='symlink',target=s)
            elif s.startswith('version https://git-lfs.github.com/spec/v1\n'):d['status']='lfs_pointer'
            else:
                d['lines']=s.count('\n')+int(bool(s) and not s.endswith('\n'))
                if lang:
                    d.update(syntax(raw,lang))
                    if lang=='python':
                        m=re.search(r'(?ms)\A(?:\s*#[^\n]*\n|\s*\n)*\s*[rRuU]?(?:"""|\x27\x27\x27)(.*?)(?:"""|\x27\x27\x27)',s)
                        if m:d['note']=short(m[1],280)
                    else:
                        m=re.match(r'\s*/\*\*(.*?)\*/',s,re.S)
                        if m:d['note']=short(re.sub(r'(?m)^\s*\*','',m[1]),280)
                else:outline(d,ext,s)
            yield d
    finally:
        proc.stdin.close();proc.stdout.close();proc.wait()
def stats(records):
    code=[d for d in records if 'parser' in d]
    return dict(entries=len(records),bytes=sum(d.get('bytes',0) for d in records),source_files=len(code),source_lines=sum(d['lines'] for d in code),symbols=sum(len(d['symbols']) for d in code),status=Counter(d['status'] for d in records),role=Counter(d['role'] for d in records),language=Counter(d['parser'] for d in code))
def dump(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def main():
    ap=argparse.ArgumentParser();ap.add_argument('root',type=Path);ap.add_argument('dest',type=Path);a=ap.parse_args()
    a.dest.mkdir(parents=True,exist_ok=True)
    summary={}
    with (a.dest/'catalog.js').open('w') as web:
        web.write('window.catalog=[\n')
        for repo in REPOS:
            records=list(rows(a.root/repo))
            with (a.dest/(repo+'.jsonl')).open('w') as f:
                for d in records:
                    f.write(dump(d)+'\n')
                    w={k:v for k,v in d.items() if k in ('path','role','lines','bytes','owner','origin','revision','status','parser','note','jobs','keys','headings','frequent_calls','target')}
                    w.update(repo=repo,symbols=[[nm,l,e] for nm,_,l,e in d.get('symbols',[])])
                    web.write(dump(w)+',\n')
            summary[repo]={}
            for owner in sorted({d['owner'] for d in records}):
                subset=[d for d in records if d['owner']==owner]
                summary[repo][owner]=dict(origin=subset[0]['origin'],revision=subset[0]['revision'],**stats(subset))
            print(repo,len(records),flush=True)
        web.write('];')
    (a.dest/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':main()
