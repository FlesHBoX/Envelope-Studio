"""Online provider and content-addressed local cache (no document data sent)."""
from pathlib import Path
import asyncio, hashlib, json, re
from collections import OrderedDict
from dataclasses import dataclass
from xml.parsers import expat
from xml.dom import minidom
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET
from .model import MAX_ASSET

BASE = 'https://api.iconify.design'
ID = re.compile(r'^[a-z0-9-]+:[a-z0-9-]+$')

def fetch(url, limit=MAX_ASSET):
    req = Request(url, headers={'User-Agent':'EnvelopeStudio/0.3'})
    with urlopen(req, timeout=15) as response:
        data = response.read(limit+1)
    if len(data)>limit: raise ValueError('Download exceeds size limit.')
    return data

def validate_svg(data):
    """Accept ordinary SVG 1.x declarations, never resolve a DTD or entity."""
    if len(data)>MAX_ASSET: raise ValueError('SVG exceeds size limit.')
    parser=expat.ParserCreate(); had_dtd=False
    def doctype(name, system, public, internal):
        nonlocal had_dtd
        had_dtd=True
        allowed={('http://www.w3.org/TR/2001/REC-SVG-20010904/DTD/svg10.dtd','-//W3C//DTD SVG 1.0//EN'),
                 ('http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd','-//W3C//DTD SVG 1.1//EN'),
                 ('http://www.w3.org/Graphics/SVG/1.1/DTD/svg11-basic.dtd','-//W3C//DTD SVG 1.1 Basic//EN'),
                 ('http://www.w3.org/Graphics/SVG/1.1/DTD/svg11-tiny.dtd','-//W3C//DTD SVG 1.1 Tiny//EN')}
        if name!='svg' or internal or (system,public) not in allowed:
            raise ValueError('Unsupported SVG DTD or internal entity declarations.')
    def forbidden(*_): raise ValueError('SVG entities or external references are not supported.')
    parser.StartDoctypeDeclHandler=doctype; parser.EntityDeclHandler=forbidden
    parser.ExternalEntityRefHandler=forbidden; parser.ProcessingInstructionHandler=forbidden
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    try: parser.Parse(data,True); root=ET.fromstring(data)
    except (expat.ExpatError,ET.ParseError) as e: raise ValueError(f'Invalid SVG XML: {e}') from e
    if root.tag.split('}')[-1] != 'svg': raise ValueError('Not an SVG file.')
    def check_css(value):
        if any(x in value for x in ('\\','@','/*')) or any(not ref.strip().strip(chr(34)+chr(39)).startswith('#') for ref in re.findall(r'url\s*\(([^)]*)\)',value,re.I)):
            raise ValueError('External or unsupported SVG CSS references.')
    for el in root.iter():
        tag=el.tag.split('}')[-1].lower()
        if tag in ('script','foreignobject','image','animate','animatetransform','animatemotion','animatecolor','set','discard','audio','video','iframe'):
            raise ValueError('Only static, self-contained SVG artwork is supported.')
        if tag=='style': check_css(''.join(el.itertext()))
        for attr,val in el.attrib.items():
            name=attr.split('}')[-1].lower()
            if name.startswith('on') or name=='base' or (name in ('href','src') and not val.startswith('#')):
                raise ValueError('External SVG references are not supported.')
            if name=='style' or re.search(r'url\s*\(',val,re.I): check_css(val)
    if had_dtd:
        # Expat already rejected custom entities and unapproved declarations.
        # Preserve comments (which may contain copyright notices).
        dom=minidom.parseString(data)
        dom.removeChild(dom.doctype)
        return dom.toxml(encoding='utf-8')
    return data

class PreviewCache:
    """Bounded session cache of validated source bytes plus provenance."""
    def __init__(self,limit=64*1024*1024): self.limit=limit; self.data=OrderedDict(); self.size=0
    def get(self,key):
        if key not in self.data:return None
        self.data.move_to_end(key); return self.data[key]
    def put(self,key,value):
        if key in self.data:self.size-=len(self.data.pop(key)[0])
        if len(value[0])>self.limit:return
        self.data[key]=value; self.size+=len(value[0])
        while self.size>self.limit:self.size-=len(self.data.popitem(last=False)[1][0])

@dataclass
class SearchPage:
    results: list
    has_more: bool = False
    cursor: str | int | None = None


def paginated_args(args, schema, page, cursor=None):
    """Use the server's advertised input schema for continuation requests."""
    properties=schema.get('properties', {})
    args=dict(args)
    if 'cursor' in properties and cursor is not None:
        args['cursor']=cursor
    elif 'page' in properties:
        prop=properties['page']; start=prop.get('default',prop.get('minimum',1))
        if not isinstance(start,int) or isinstance(start,bool):start=1
        args['page']=start+page-1
    elif 'offset' in properties:
        args['offset']=(page-1)*args['limit']
    else:
        raise ValueError('SVG Repo does not advertise a supported pagination parameter. Use Browse SVG Repo in browser.')
    return args


def page_info(data, count, page, limit=24):
    """Prefer explicit continuation metadata; fall back to full-page detection."""
    if not isinstance(data,dict):return count>=limit,None
    meta={**data,**(data.get('pagination') if isinstance(data.get('pagination'),dict) else {})}
    cursor=meta.get('next_cursor',meta.get('nextCursor'))
    if not isinstance(cursor,(str,int)) or isinstance(cursor,bool):cursor=None
    if not count:return False,None
    for key in ('has_more','hasMore','has_next','hasNext','has_next_page'):
        if isinstance(meta.get(key),bool):return meta[key],cursor
    for key in ('next_page','nextPage','next_cursor','nextCursor'):
        if key in meta:return meta[key] is not None and meta[key] is not False and meta[key]!='',cursor
    total=meta.get('total_pages',meta.get('totalPages'))
    if isinstance(total,int) and not isinstance(total,bool):return page<total,cursor
    total=meta.get('total_count',meta.get('total'))
    if isinstance(total,int) and not isinstance(total,bool):return page*limit<total,cursor
    return count>=limit,cursor


class SearchSession:
    """State of one explicit query, independent of the editable UI fields."""
    def __init__(self,provider,query,style):
        self.provider=provider;self.query=query;self.style=style
        self.page=0;self.cursor=None;self.has_more=True;self.seen=set()
    def append(self,result):
        fresh=[]
        for record in result.results:
            key=(record['provider'],record['id'])
            if key not in self.seen:self.seen.add(key);fresh.append(record)
        self.page+=1;self.cursor=result.cursor
        # Stop if a provider ignores pagination or returns a repeated/empty page.
        self.has_more=bool(fresh and result.has_more)
        return fresh

class IconifyProvider:
    name='Iconify'
    def search(self, query, style="all"):
        data=json.loads(fetch(BASE+'/search?'+urlencode({'query':query,'limit':64}), 2*1024*1024))
        results=[]
        for id in data.get('icons',[]):
            if not ID.fullmatch(id): continue
            prefix,name=id.split(':')
            info=data.get('collections',{}).get(prefix,{})
            license=info.get('license',{})
            # Only offer results with documented licenses.
            if not license.get('title') or not license.get('url'): continue
            results.append(dict(id=id,name=name.replace('-',' '),provider=self.name,
                collection=info.get('name',prefix),author=info.get('author',{}),license=license,
                source=f'https://icon-sets.iconify.design/{prefix}/{name}/'))
        return results
    def search_page(self,query,style='all',page=1,cursor=None):
        return SearchPage(self.search(query,style)) if page==1 else SearchPage([])
    def thumbnail(self,result):return self.download(result),result,True
    def download(self, result):
        id=result['id']
        if not ID.fullmatch(id): raise ValueError('Invalid icon ID.')
        prefix,name=id.split(':')
        data=fetch(f'{BASE}/{prefix}/{name}.svg?color=%23000000')
        return validate_svg(data)

class SVGRepoProvider:
    name='SVG Repo'
    endpoint='https://mcp.svgrepo.com'
    styles=('all','monocolor','outlined','filled','multicolor','duotone','rounded','sharp','icon','glyph')

    async def _call_async(self, tool, arguments):
        # The official SDK handles HTTP sessions, initialization and SSE.
        try:
            from mcp import ClientSession
        except ImportError as e:raise ValueError('SVG Repo requires the MCP SDK. Run setup.bat again.') from e
        from mcp.client.streamable_http import streamablehttp_client
        from datetime import timedelta
        async with streamablehttp_client(self.endpoint,timeout=timedelta(seconds=20),sse_read_timeout=timedelta(seconds=30)) as (read,write,_):
            async with ClientSession(read,write,read_timeout_seconds=timedelta(seconds=30)) as session:
                await session.initialize()
                arguments=dict(arguments)
                continuation=arguments.pop('_pagination',None)
                if continuation is not None:
                    tools=await session.list_tools()
                    definition=next((t for t in tools.tools if t.name==tool),None)
                    if definition is None:raise ValueError('SVG Repo search tool is unavailable.')
                    arguments=paginated_args(arguments,definition.inputSchema,**continuation)
                response=await session.call_tool(tool,arguments)
                if response.isError: raise ValueError('SVG Repo: '+ ' '.join(getattr(x,'text','') for x in response.content)[:500])
                if response.structuredContent is not None:
                    structured=response.structuredContent
                    return structured.get('result',structured) if isinstance(structured,dict) else structured
                for block in response.content:
                    try:return json.loads(block.text)
                    except (AttributeError,ValueError):continue
                raise ValueError('SVG Repo returned an unrecognized response.')
    def _call(self,tool,args):return asyncio.run(self._call_async(tool,args))
    @staticmethod
    def _record(row):
        id=str(row.get('id','')); slug=row.get('slug','')
        if not id.isdigit() or not isinstance(slug,str) or not re.fullmatch(r'[a-zA-Z0-9-]+',slug):raise ValueError('SVG Repo returned an invalid asset ID.')
        title=row.get('title') or row.get('name') or slug.replace('-',' ')
        collection=row.get('collection') or ''
        if isinstance(collection,dict):collection=collection.get('name') or collection.get('slug') or ''
        lic=row.get('license') or {}
        if isinstance(lic,str):lic={'title':lic}
        lic={'title':lic.get('title') or lic.get('name') or lic.get('label') or lic.get('type') or 'Check original asset license','url':lic.get('url') or row.get('license_url') or f'https://www.svgrepo.com/svg/{id}/{slug}/'}
        return dict(id=id,slug=slug,name=str(title),provider='SVG Repo',collection=str(collection),license=lic,author=row.get('author'),source=f'https://www.svgrepo.com/svg/{id}/{slug}/',download_url=row.get('download_url'),preview_url=row.get('preview_url'))
    def search(self,query,style='all'):
        return self.search_page(query,style).results
    def search_page(self,query,style='all',page=1,cursor=None):
        if not isinstance(page,int) or page<1:raise ValueError('Invalid search page.')
        if style not in self.styles:raise ValueError('Unknown SVG Repo style.')
        if not 2<=len(query)<=20 or len(query.split())>2:raise ValueError('SVG Repo searches accept one or two keywords, 2–20 characters total.')
        args={'query':query,'limit':24}
        if style!='all':args['style']=style
        if page>1:args['_pagination']={'page':page,'cursor':cursor}
        data=self._call('search_icons',args)
        rows=data if isinstance(data,list) else next((data[k] for k in ('icons','results','items') if isinstance(data.get(k),list)),None)
        if rows is None:raise ValueError('Unrecognized SVG Repo search result structure.')
        more,next_cursor=page_info(data,len(rows),page,args['limit'])
        return SearchPage([self._record(row) for row in rows],more,next_cursor)
    def retrieve(self,result):
        args={'id':int(result['id']),'slug':result['slug']}
        data=self._call('get_icon',args)
        row=data.get('icon',data) if isinstance(data,dict) else data
        if not isinstance(row,dict):raise ValueError('Unrecognized SVG Repo asset details.')
        meta=self._record({**result,**row,'id':result['id'],'slug':result['slug']})
        meta['catalog_details']=row
        if meta['license']['title']=='Check original asset license':raise ValueError('SVG Repo did not return license metadata; check the source page.')
        url=meta.get('download_url')
        if not isinstance(url,str) or urlsplit(url).scheme!='https' or urlsplit(url).hostname not in ('www.svgrepo.com','svgrepo.com') or urlsplit(url).path!=f"/download/{meta['id']}/{meta['slug']}.svg":
            raise ValueError('SVG Repo did not return a verified download URL.')
        return validate_svg(fetch(url)),meta
    def thumbnail(self,result):
        # Prefer the provider's actual preview URL; never substitute a guessed URL.
        url=result.get('preview_url')
        if isinstance(url,str):
            u=urlsplit(url)
            if u.scheme=='https' and u.hostname in ('svgrepo.com','www.svgrepo.com') and u.username is None and u.password is None and u.port in (None,443):
                data=fetch(url,2*1024*1024)
                if data.lstrip().startswith(b'<') or data.startswith((b'\xef\xbb\xbf',b'\xff\xfe',b'\xfe\xff')):data=validate_svg(data)
                elif not data.startswith((b'\x89PNG\r\n\x1a\n',b'\xff\xd8\xff',b'RIFF')):raise ValueError('Unsupported thumbnail format.')
                return data,result,False
        # Older API responses may omit previews. Retrieve the verified SVG once,
        # in a serial worker, and reuse those bytes if the user adds it.
        data,meta=self.retrieve(result);return data,meta,True
    def download(self,result):return self.retrieve(result)[0]

class Library:
    def __init__(self, path):
        self.path=Path(path); self.path.mkdir(parents=True,exist_ok=True)
    def store(self,data,suffix,meta):
        suffix=suffix.lower().lstrip('.')
        if suffix=='jpeg': suffix='jpg'
        if suffix not in ('svg','png','jpg') or not data or len(data)>MAX_ASSET: raise ValueError('Unsupported artwork.')
        if suffix=='svg': data=validate_svg(data)
        key=hashlib.sha256(data).hexdigest()+'.'+suffix
        path=self.path/key
        path.write_bytes(data)
        path.with_suffix(path.suffix+'.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
        return path
    def entries(self):
        for p in sorted(self.path.glob('*.json')):
            try:
                asset=p.with_suffix('')
                if asset.is_file(): yield asset,json.loads(p.read_text(encoding='utf-8'))
            except (ValueError,OSError): continue
