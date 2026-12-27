"""Build the offline win-x64 folder, using a reviewed file list and local SDK."""
from pathlib import Path
import hashlib
import os
import struct
import subprocess
import sys
import zipfile

HERE = Path(__file__).resolve().parent
STAGE = HERE / "stage"
SDK = Path(os.environ.get("WEBVIEW2_SDK",Path.home()/".nuget/packages/microsoft.web.webview2/1.0.3719.77"))
CSC = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
VERSION = "BroGen-Structure-0.3.0-rc.1"
FOLDER = "BroGen-Structure/"
DLL = ["Microsoft.Web.WebView2."+s+".dll" for s in ("Core","WinForms")]
OUT = HERE/(VERSION+"-win-x64.zip")


def icon():
    # Original pixel-letter mark. Each image is a bottom-up 32-bit DIB.
    frames = []
    for w in (16,32,48,64,128):
        data = bytearray()
        for row in range(w-1,-1,-1):
            for col in range(w):
                x,y=col*16//w,row*16//w
                off = min(x,15-x)+min(y,15-y)<2
                xx=x-(12-y)//5
                ink = (3<=xx<6 and 2<=y<13 or
                       4<=xx<11 and y in (2,3,6,7,11,12) or
                       9<=xx<12 and y in (3,4,5,8,9,10,11))
                r,g,b=(255,222-11*y,58-3*y) if ink else (23,28,35)
                data.extend([b,g,r,0] if off else [b,g,r,255])
        frames.append((w,struct.pack("<IiiHH6I",40,w,w*2,1,32,0,len(data),0,0,0,0)
                          +data+bytes(((w+31)//32)*4*w)))
    out = bytearray(struct.pack("<HHH",0,1,len(frames)))
    pos = 6+len(frames)*16
    for w,f in frames:
        out.extend(struct.pack("<BBBBHHII",w,w,0,0,1,32,len(f),pos))
        pos += len(f)
    return out + b"".join(f for _,f in frames)


def put(name,data):
    p=STAGE/name
    if not p.resolve().is_relative_to(STAGE): raise ValueError(name)
    p.parent.mkdir(exist_ok=True,parents=True)
    if not p.exists() or p.read_bytes()!=data: p.write_bytes(data)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def compile_host(qa=False):
    target = "DesktopCheck.exe" if qa else "BroGen.exe"
    args = [str(CSC),"/nologo","/platform:x64","/target:winexe","/optimize+","/codepage:65001",
            "/out:"+str(STAGE/target),"/win32manifest:"+str(HERE/"brogen.manifest"),
            "/r:System.Windows.Forms.dll","/r:System.Drawing.dll"]
    args += ["/r:"+str(STAGE/n) for n in DLL]
    if qa:
        args += ["/r:"+str(STAGE/"BroGen.exe"), str(HERE/"check.cs")]
    else:
        ico=HERE/"brogen.ico"
        ico.write_bytes(icon())
        args += ["/win32icon:"+str(ico),str(HERE/"host.cs")]
    subprocess.run(args,check=True)


def sources():
    root = HERE.parent
    for name in (HERE / "app-files.txt").read_text("utf8").splitlines():
        path = root / name
        if path.resolve() != path or not path.is_relative_to(root) or not path.is_file():
            raise ValueError(name)
        if {"saved", "Levels", ".git", ".venv", "desktop"} & set(Path(name).parts):
            raise ValueError(name)
        yield name, path

def stage():
    for name, path in sources():
        put("app/"+name, path.read_bytes())
    put("LICENSE", (HERE.parent/"LICENSE").read_bytes())
    for n in ("desktop.py","level_store.py","foreign.py"): put("app/"+n,(HERE/n).read_bytes())
    put("README.md",(HERE/"README.md").read_bytes())
    for n in DLL: put(n,(SDK/"lib/net462"/n).read_bytes())
    put("WebView2Loader.dll",(SDK/"runtimes/win-x64/native/WebView2Loader.dll").read_bytes())
    for n in ["LICENSE.txt","NOTICE.txt"]: put("notices/WebView2-"+n,(SDK/n).read_bytes())
    compile_host()
    if "--qa" in sys.argv: compile_host(True)


def pack():
    subprocess.run([sys.executable,"-I","-B","-S","-X","utf8",str(HERE/"runtime.py")],check=True)
    allowed = {"app/"+name for name, _ in sources()}
    allowed.add("LICENSE")
    allowed.update(["README.md","BroGen.exe","WebView2Loader.dll","app/desktop.py","app/level_store.py","app/foreign.py",
                    "notices/WebView2-LICENSE.txt","notices/WebView2-NOTICE.txt",*DLL])
    files={}
    for path in sorted(STAGE.rglob("*")):
        if not path.is_file(): continue
        name=path.relative_to(STAGE).as_posix()
        if name=="DesktopCheck.exe": continue
        if not name.startswith("runtime/"): allowed.remove(name)
        assert path.resolve()==path and path.suffix.lower() not in (".bfc",".path",".log",".pyc")
        assert not {"saved","Levels","__pycache__"} & set(path.parts)
        files[name]=path
    assert not allowed
    tmp=OUT.with_suffix(".building")
    sums=[]
    with zipfile.ZipFile(tmp,"w",zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        z.writestr(FOLDER+"Levels/",b"")
        for name,path in files.items():
            data=path.read_bytes()
            z.writestr(FOLDER+name,data)
            sums.append(sha(data)+"  "+name+"\n")
        z.writestr(FOLDER+"SHA256SUMS.txt","".join(sums))
    with zipfile.ZipFile(tmp) as z:
        assert z.testzip() is None and len(z.namelist())==len(files)+2
    tmp.replace(OUT)
    digest=sha(OUT.read_bytes())
    OUT.with_suffix(".zip.sha256").write_text(f"{digest}  {OUT.name}\n","ascii")
    print(OUT.name,len(files),OUT.stat().st_size,digest)


if __name__=="__main__":
    if not __debug__: raise SystemExit("Run without -O")
    stage()
    if "--pack" in sys.argv: pack()
