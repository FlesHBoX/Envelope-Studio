"""Local-only library organization, separate from source/licensing metadata."""
import json, os, time
from pathlib import Path

def tags_from_text(text):return sorted({t.strip() for t in text.split(',') if t.strip()},key=str.casefold)
class LibraryIndex:
    def __init__(self,path):
        self.path=Path(path)
        try:self.data=json.loads(self.path.read_text(encoding='utf-8'));assert isinstance(self.data,dict)
        except (OSError,ValueError,AssertionError):self.data={}
    def get(self,path):
        row=self.data.get(Path(path).name,{})
        return row if isinstance(row,dict) else {}
    def update(self,path,**changes):
        key=Path(path).name;self.data[key]={**self.get(path),**changes}
        tmp=self.path.with_suffix('.tmp');tmp.write_text(json.dumps(self.data,indent=2),encoding='utf-8');os.replace(tmp,self.path)
    def used(self,path):self.update(path,last_used=time.time())
    def filtered(self,entries,query='',category='',favorites=False,sort='name',tag=''):
        rows=[]
        for path,meta in entries:
            info=self.get(path);name=str(meta.get('name',path.stem));cat=info.get('category','');tags=info.get('tags',[])
            if favorites and not info.get('favorite'):continue
            if category and cat!=category:continue
            if tag and not any(t.casefold()==tag.casefold() for t in tags):continue
            if query.casefold() not in ' '.join([name,str(meta.get('collection','')),cat,*tags]).casefold():continue
            rows.append((path,meta,info))
        rows.sort(key=lambda row:(row[1].get('name',row[0].stem).casefold(),row[0].name))
        if sort=='recent':rows.sort(key=lambda row:row[2].get('last_used',0),reverse=True)
        if sort=='favorites':rows.sort(key=lambda row:bool(row[2].get('favorite')),reverse=True)
        return rows
