"""The desktop shelf follows actual Levels/*.bfc files. Previews are a content cache."""
from pathlib import Path
from hashlib import sha256
import copy
import json
import os
import secrets
import uuid

import portable_bfc as bfc


def sha(raw):
    return sha256(raw).hexdigest()


def key(path):
    return sha(path.name.encode("utf8"))


def content(path):
    with path.open("rb") as stream:
        data=stream.read(bfc.MAX_FILE+1)
    if len(data)>bfc.MAX_FILE:
        raise ValueError("文件超出单次读取上限。")
    return data


def write_new(root,stem,raw):
    # Same-volume atomic publication on Windows. rename fails if the target
    # exists, even when another application created it after enumeration.
    with (root/(".brogen-"+uuid.uuid4().hex+".tmp")).open("xb") as stream:
        temp=Path(stream.name)
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    for i in range(1,100001):
        dst=root/(stem+("" if i==1 else "-"+str(i))+".bfc")
        try:
            if os.name=="nt":
                temp.rename(dst)
            else:
                os.link(temp,dst)
                temp.unlink()
            return dst
        except FileExistsError:
            continue
    raise ValueError("同名地图过多，未覆盖任何旧图。")


class Library:
    def __init__(self,core,levels):
        self.core=core
        self.levels=Path(levels).absolute()
        if self.levels.is_symlink() or self.levels.is_junction():
            raise ValueError("请使用实际的 Levels 目录。")
        self.levels.mkdir(exist_ok=True)
        self.index=core.root/"index"
        self.index.mkdir(exist_ok=True)
        core.desktop_mode=True
        core.library=self
        core.mounts.append(("archive/",core.root/"archive",r"[a-f0-9]{64}/map\.png"))

    def __getattr__(self,name):
        return getattr(self.core,name)

    def files(self):
        paths=[p for p in self.levels.iterdir() if p.suffix.lower()==".bfc" and not p.is_symlink() and p.is_file()]
        return {key(p):p for p in paths}

    def record(self,path,digest):
        file=self.index/(digest+".json")
        if not file.is_file():return
        row=json.loads(file.read_bytes())
        entry=row["entry"]
        view=entry["new"]
        preview=(self.core.root/view["png"]).resolve()
        if not preview.is_relative_to(self.core.root/"saved") or not preview.is_file():return
        view["file"]="levels/"+key(path)+"-"+digest+".bfc"
        view["levelName"]=path.name
        entry["created"]=path.stat().st_mtime_ns//1000000
        return row

    def catalogue(self):
        result=[]
        if not next(self.index.glob("*.json"),None):return result
        for path in self.files().values():
            try:
                if path.stat().st_size>bfc.MAX_FILE:continue
                row=self.record(path,sha(content(path)))
                if row:result.append(dict(name=path.name,kind=row["kind"],entries=[row["entry"]]))
            except (OSError,ValueError,KeyError,TypeError):
                continue
        return sorted(result,key=lambda g:g["entries"][0]["created"],reverse=True)

    def catalog(self,live=False):
        return self.catalogue() if live else []

    def resolve(self,reference):
        import re
        match=re.fullmatch(r"levels/([a-f0-9]{64})-([a-f0-9]{64})\.bfc",reference)
        if match:
            path=self.files().get(match[1])
            if path and sha(content(path))==match[2]:
                row=self.record(path,match[2])
                if row:return row["entry"]["new"],path
        raise ValueError("Levels 中的地图已改名、移动或修改，请重新打开。")

    def publish(self,group,names=None):
        results=[]
        for original in group["entries"]:
            # Keep only the playable view. Auxiliary geometry trials and
            # their intermediate images never enter the game's directory.
            entry=copy.deepcopy({k:v for k,v in original.items()
                             if k=="new" or not (isinstance(v,dict) and v.get("file"))})
            if entry.get("depth"):
                entry.update(depth=False,frames=[],control=None)
            view=entry["new"]
            src=(self.core.root/view["file"]).resolve()
            if not src.is_relative_to(self.core.root/"saved"):raise ValueError("无效的地图来源。")
            raw=content(src)
            digest=sha(raw)
            tmp=self.index/(secrets.token_hex(16)+".tmp")
            tmp.write_text(json.dumps(dict(kind=group["kind"],entry=entry),ensure_ascii=False),"utf8")
            tmp.replace(self.index/(digest+".json"))
            stem=names[view["seed"]] if names else "BroGen-{theme}-{seed}-{w}x{h}-v{edition}".format(**view)
            path=write_new(self.levels,stem,raw)
            if content(path)!=raw:raise ValueError("写入后文件发生变化，请检查 Levels。")
            results.append(self.record(path,digest)["entry"])
        return dict(group,entries=results)

    def create(self,seed,count,kind,theme,variant,*args,**kw):
        # Make different editions distinguishable inside the game's campaign list.
        names={}
        width,height=kw.get('width',100),kw.get('height',60)
        for number in range(seed,seed+count):
            stem=f"BroGen-{theme}-{number}-{width}x{height}-v{variant}"
            candidate=stem
            suffix=1
            while (self.levels/(candidate+".bfc")).exists():
                suffix+=1
                candidate=f"{stem}-{suffix}"
            names[number]=candidate
        token=self.core.canvas.campaign_names.set(names)
        try:group=self.core.create(seed,count,kind,theme,variant,*args,**kw)
        finally:self.core.canvas.campaign_names.reset(token)
        try:return self.publish(group,names)
        except OSError as ex:
            raise ValueError("无法保存到程序旁的 Levels，请检查目录写入权限和剩余空间。") from ex

    def open_level(self,data):
        import foreign
        files=self.files()
        if not data:
            rows=[]
            for token,path in files.items():
                try:rows.append(dict(id=token,name=path.name,stamp=path.stat().st_mtime_ns//1000000))
                except FileNotFoundError:pass
            return dict(files=sorted(rows,key=lambda f:-f["stamp"]))
        path=files.get(data.get("id"))
        if not path:raise ValueError("该文件已移动，请重新读取 Levels。")
        digest=sha(content(path))
        record=self.record(path,digest)
        if record:return dict(group=dict(name=path.name,kind=record["kind"],entries=[record["entry"]]))
        if "level" not in data:return dict(levels=foreign.describe(path))
        level=data["level"]
        if type(level)!=int or level<1:raise ValueError("关卡号无效。")
        stamp=sha((digest+"."+str(level)+"."+os.getenv("BFC_RENDER_DIR","")).encode())
        folder=self.core.root/"archive"/stamp
        info=folder/"info.json"
        if not info.is_file() or not (folder/"map.png").is_file():
            folder.mkdir(exist_ok=True,parents=True)
            result=foreign.render(path,level,folder)
            if sha(content(path))!=digest:raise ValueError("文件已更改，请重新读取。")
            info.write_text(json.dumps({k:result[k] for k in ("w","h","theme","actualWeather")}),"utf8")
        return dict(json.loads(info.read_bytes()),png="archive/"+stamp+"/map.png")
