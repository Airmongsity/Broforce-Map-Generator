"""A loopback-only, token-protected frontend for the local research generator."""
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlsplit
import argparse,threading,secrets,webbrowser,traceback,re
from pathlib import Path
import json
SHARED=Path(__file__).resolve().parent
UI_FILES={'shell.js','art.js','ui.js','levels.js','terms.js','routes.js','layout.css'}
from functools import lru_cache
from io import BytesIO
from skin import skin_json,skin_lock
mutex=threading.Lock()
preview_lock=threading.Lock()
thumb_slots=threading.Semaphore(2)

@lru_cache(maxsize=256)
def thumbnail(path,stamp):
    # Avoid decoding dozens of full-size maps in the browser when scrolling history.
    from PIL import Image
    with thumb_slots,Image.open(path) as im,BytesIO() as out:
        im.thumbnail((232,136),Image.Resampling.BILINEAR)
        im.save(out,format='PNG')
        return out.getvalue()
def valid_terms(d):
    return (isinstance(d,dict) and d.keys()=={'theme','objects','units'}
            and all(v in ('en','zh','both') for v in d.values()))
def read_terms(preferences):
    try:
        data=json.loads(preferences.read_text(encoding='utf8'))
        if valid_terms(data):return data
    except (OSError,ValueError):pass
    return None

class Local(BaseHTTPRequestHandler):
    # A stage supplies its own settings location, catalog, file mounts and generators.
    backend=None
    def log_message(self,*args):pass
    def reply(self,code,data,mime='application/json; charset=utf-8'):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode()
        self.headers_for(code,mime,len(data))
        try:self.wfile.write(data)
        except ConnectionError:pass
    def headers_for(self,code,mime,size=None):
        self.send_response(code)
        self.send_header('Content-Type',mime)
        if size is not None:self.send_header('Content-Length',str(size))
        else:
            self.send_header('Connection','close')
            self.close_connection=True
        self.send_header('Cache-Control','no-store' if not mime.startswith('image') else 'private, max-age=3600')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
    def event(self,data):
        try:
            self.wfile.write(json.dumps(data,ensure_ascii=False,separators=(',',':')).encode()+b'\n')
            self.wfile.flush()
        except ConnectionError:pass  # Finish saving the batch even after a tab closes.
    def allowed(self):
        return self.headers.get('Host')==self.server.address
    def do_GET(self):
        if not self.allowed():return self.reply(403,{})
        name=urlsplit(self.path).path[1:] or 'index.html'
        if name=='skin.json':
            with skin_lock:
                scripts=tuple(self.backend.asset_root/f for f in sorted(self.backend.scripts))
                scripts+=tuple(getattr(self.backend,'assets',{}).values())
                return self.reply(200,skin_json(scripts))
        app=self.backend
        if name==app.gallery:
            import os
            code='window.outputMode='+json.dumps('BfcRender' if os.environ.get('BFC_RENDER_DIR') else '结构预览')+';'
            if getattr(self.server,'desktop',False):
                code+="window.broDesktop=true;document.documentElement.classList.add('desktop');"
            code+='window.ticket='+json.dumps(self.server.token)+';window.groups='+json.dumps(app.catalog(True),ensure_ascii=False,separators=(',',':'))+';'
            code+='window.termOptions='+json.dumps(read_terms(app.preferences))+';'
            code+='window.mapOptions='+json.dumps(app.map_options)+';'
            if hasattr(app,'remix'):code+='window.freezeGrid=true;'
            if hasattr(app,'theme_options'):
                code+='window.broThemes='+json.dumps(app.theme_options,ensure_ascii=False,separators=(',',':'))+';'
            return self.reply(200,code.encode(),'application/javascript; charset=utf-8')
        assets=getattr(app,'assets',{})
        if name=='index.html' or name in app.scripts or name in assets or name.removeprefix('workbench/') in UI_FILES:
            path=SHARED/name.split('/')[-1] if name.removeprefix('workbench/') in UI_FILES else assets.get(name,app.asset_root/name)
            return self.reply(200,path.read_bytes(),{'html':'text/html','js':'application/javascript','css':'text/css'}[name.split('.')[-1]]+'; charset=utf-8')
        if name=='favicon.ico':return self.reply(204,b'')
        for prefix,base,pattern in app.mounts:
            if not name.startswith(prefix):continue
            rel=name[len(prefix):]
            if not re.fullmatch(pattern,rel):continue
            f=(base/rel).resolve()
            if f.is_relative_to(base) and f.is_file():
                if f.suffix=='.png' and urlsplit(self.path).query=='thumb':
                    try:return self.reply(200,thumbnail(f,f.stat().st_mtime_ns),'image/png')
                    except (ImportError,OSError):pass
                return self.reply(200,f.read_bytes(),{'.json':'application/json','.png':'image/png','.bfc':'application/octet-stream','.npy':'application/octet-stream'}[f.suffix])
        return self.reply(404,{})
    def do_POST(self):
        if not (self.allowed() and self.headers.get('Origin')=='http://'+self.server.address and
                self.headers.get('X-Local-Token')==self.server.token):return self.reply(403,{})
        library=self.path=='/levels' and getattr(self.server,'desktop',False)
        if not library and self.path not in ('/stop','/generate','/preferences','/preview'):return self.reply(404,{})
        app=self.backend
        preferences=app.preferences
        lock=preview_lock if self.path=='/preview' else mutex
        if not lock.acquire(blocking=False):return self.reply(409,{'error':'已有渲染正在运行。'})
        streaming=False
        try:
            if self.path=='/stop':
                self.reply(200,{'ok':True})
                threading.Thread(target=self.server.shutdown,daemon=True).start()
                return
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=(8192 if self.path in ('/generate','/preview') else 512):return self.reply(400,{})
            d=json.loads(self.rfile.read(n))
            if library:
                if not isinstance(d,dict):raise ValueError('无效的关卡选择。')
                try:return self.reply(200,app.open_level(d))
                except (OSError,RuntimeError) as ex:raise ValueError('读取或渲染失败。'+str(ex)[:240]) from ex
            if self.path=='/preferences':
                if not valid_terms(d):return self.reply(400,{})
                tmp=preferences.with_suffix('.'+secrets.token_hex(5)+'.tmp')
                tmp.write_text(json.dumps(d),encoding='utf8')
                tmp.replace(preferences)
                return self.reply(200,{'ok':True})
            seed=d['seed'];count=d['count']
            if type(seed)!=int or type(count)!=int or not -2147483648<=seed<=2147483648-count or count not in (1,4,12):
                raise ValueError('检查 32 位整数种子和生成张数。')
            kind=d['kind'];theme=d['theme'];variant=d['variant'];mode=d['mode']
            if kind not in ('auto',*app.KINDS) or theme not in app.THEMES or mode not in app.MODES or type(variant)!=int or not 0<=variant<=2147483647:
                raise ValueError('未知的生成选项。')
            sketch=d.get('sketch')
            kw=dict(width=d.get('width',100),height=d.get('height',60),weather=d.get('weather','auto'))
            from brogen import canvas
            with canvas.request(**kw):app.validate(sketch)
            from brogen import script_export
            kw['event_mode']=d.get('eventMode','off')
            script_export.validate(kw['event_mode'])
            if 'source' in d:
                if count!=1 or not isinstance(d['source'],dict) or not hasattr(app,'remix'):
                    raise ValueError('同图换布置需要一张有效的原图。')
                kw['source']=d['source']
            if self.path=='/preview':return self.reply(200,app.preview(seed,kind,theme,variant,mode,sketch,**kw))
            streaming=self.headers.get('Accept')=='application/x-ndjson'
            if streaming:self.headers_for(200,'application/x-ndjson; charset=utf-8')
            result=app.create(seed,count,kind,theme,variant,mode,sketch,self.event if streaming else None,**kw)
            if streaming:self.event(dict(type='done',group=result))
            else:self.reply(200,result)
        except (ValueError,TypeError,KeyError) as e:
            if streaming:self.event(dict(type='error',message=str(e)))
            else:self.reply(400,{'error':str(e)})
        except Exception as e:
            traceback.print_exc()
            if streaming:self.event(dict(type='error',message='生成失败，请查看运行日志和 saved 目录。'))
            else:self.reply(500,{'error':'本地生成失败，原始结果留在 saved。'+str(e)[:280]})
        finally:lock.release()
def main(handler):
    p=argparse.ArgumentParser();p.add_argument('--no-browser',action='store_true');p.add_argument('--port',type=int,default=0)
    args=p.parse_args()
    with ThreadingHTTPServer(('127.0.0.1',args.port),handler) as server:
        server.address='127.0.0.1:'+str(server.server_port)
        server.token=secrets.token_urlsafe(32)
        url='http://'+server.address+'/'
        print(url,flush=True)
        print('BroGen · '+handler.backend.root.name+'   |   本地服务已启动。关闭此窗口或在页面中点「退出」。',flush=True)
        if not args.no_browser:webbrowser.open(url)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
