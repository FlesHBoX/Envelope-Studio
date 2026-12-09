"""Persistent recent-file helpers, independent of Qt."""
import json
import os
from pathlib import Path

LIMIT=12

def recent_read(raw):
    try: values=json.loads(raw)
    except (ValueError,TypeError):return []
    if not isinstance(values,list):return []
    return [p for p in values if isinstance(p,str) and p][:LIMIT]

def recent_add(paths,path):
    path=os.path.abspath(path)
    key=os.path.normcase(path)
    return ([path]+[p for p in paths if os.path.normcase(os.path.abspath(p))!=key])[:LIMIT]

def existing_folder(*paths):
    for p in paths:
        if p and Path(p).is_dir():return str(Path(p))
    return str(Path.home())
