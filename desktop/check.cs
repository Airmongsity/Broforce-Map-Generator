// QA only. Loads the actual release assembly, drives its embedded controls and
// replaces only the modal file destination picker. No debugging port.
using System;
using System.Diagnostics;
using System.IO;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;

sealed class Test : BroGen.Studio {
    static readonly string folder=Environment.GetEnvironmentVariable("BROGEN_CHECK");
    static string mode=Environment.GetEnvironmentVariable("BROGEN_CASE");
    static bool failed;
    static void Log(string line) { File.AppendAllText(Path.Combine(folder, "check.log"),line+"\n"); }
    [STAThread]
    static int Main() {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new Test());
        Log(failed ? "FAIL" : "closed");
        return failed ? 1 : 0;
    }
    Test() {
        WindowState=FormWindowState.Normal;
        StartPosition=FormStartPosition.Manual;
        Size=new System.Drawing.Size(1480,920);
        Location=new System.Drawing.Point(-24000,50);
        ShowInTaskbar=false;
        Opacity=0;
    }
    protected override void Fail(string msg) { Log(msg); failed=true; }
    protected override string ChoosePath(string name) {
        Log("save "+name);
        return Path.Combine(folder,"out"+Path.GetExtension(name));
    }
    async Task<string> JS(string code) { return await view.ExecuteScriptAsync(code); }
    async Task Until(string code,int seconds) {
        Stopwatch timer=Stopwatch.StartNew();
        while(timer.Elapsed.TotalSeconds<seconds) {
            if (view.CoreWebView2!=null && await JS("Boolean("+code+")")=="true") return;
            await Task.Delay(200);
        }
        throw new Exception("Timeout: "+code+" "+await JS("[$('message').textContent,$('draftStatus').textContent,params()]"));
    }
    async Task Shot(string name) {
        await Task.Delay(500);
        using(var fs=File.Create(Path.Combine(folder,name+".png")))
            await view.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,fs);
    }
    protected override async void OnShown(EventArgs e) {
        base.OnShown(e);
        try {
            await Until("typeof params=='function' && typeof window.ticket=='string' && document.readyState=='complete'",40);
            Log("init "+await JS("[window.outputMode, state.length,params(),$('width').max,$('height').max]"));
            if(mode=="history") {
                await Until("pair() && $('terrain').naturalWidth>0",30);
                await Shot("history"); Close(); return;
            }
            if(mode=="mini"){
                string snap=await JS(@"(()=>{
                    const w=$('width'),h=$('height');
                    w.focus();w.value=999;w.dispatchEvent(new Event('input'));
                    h.focus();h.value=16;h.dispatchEvent(new Event('input'));h.blur();
                    return [params().width,params().height,$('renderFx').hidden]
                })()");
                Log("snap "+snap);
                if(snap!="[384,40,true]")throw new Exception("Invalid dimension snap or draft animation");
            }
            bool native=mode=="native";
            string width=mode=="mini" ? "64" : "384";
            string height=mode=="mini" ? "40" : (native ? "60":"256");
            string w=width,h=height;
            Log("set "+await JS(@"(()=>{
                $('settings').click();$('structure').click();$('automatic').click();
                document.querySelector('#theme [data-value=BurningJungle]').click();
                $('width').value="+w+@"; $('height').value="+h+@"; $('seed').value=634546015;
                $('seed').dispatchEvent(new Event('input'));return params()})()"));
            await Until("!$('showUnits').disabled && !waiting && !fetching && pending",100);
            Log("preview "+await JS("[params(),$('draftStatus').textContent]"));
            await JS("$('generate').click()");
            if(await JS("window.outputMode==='BfcRender'")=="true"){
                await Until("$('blueprint').dataset.stage==='render' || !busy",160);
                Log("scan "+await JS("[$('draftBadge').textContent,$('renderFx').hidden,matchMedia('(prefers-reduced-motion: reduce)').matches]"));
                if(await JS("busy && !matchMedia('(prefers-reduced-motion: reduce)').matches && $('renderFx').hidden")=="true")
                    throw new Exception("Missing render animation");
                await Shot("scan-1");
                await Shot("scan-2");
            }
            await Until("!busy",200);
            if(await JS("$('renderFx').hidden")!="true")throw new Exception("Scan still running");
            Log("result "+await JS("$('message').textContent"));
            await Until("pair() && current().w=="+w+" && current().h=="+h+" && $('terrain').naturalWidth=="+w+"*32",15);
            await JS("$('dismiss').click()");
            if(await JS("window.broDesktop && ['stop','mode','title','category'].every(k=>getComputedStyle($(k)).display==='none') && $('intel').contains($('endpoints'))")!="true")
                throw new Exception("Desktop layout missing");
            await Shot("map");
            if(mode=="mini"){
                if(await JS("!pair().a && !pair().c && $('paceViews').hidden && getComputedStyle($('bfc')).display==='none' && $('levelsFolder')!==null")!="true")
                    throw new Exception("Unexpected variants");
                await JS("$('inspect').click();$('endpoints').click()");
                await Until("document.querySelectorAll('#ink text').length>=2",5);
                await Shot("inspect");
                await JS("$('endpoints').click();$('settings').click()");
                await JS("$('openExisting').click()");
                await Until("!$('readLevel').disabled",10);
                await JS("$('levelFile').value=[...$('levelFile').options].find(x=>x.text.includes('多关')).value;$('levelFile').dispatchEvent(new Event('change'))");
                await Until("!$('readLevel').disabled && $('levelNumber').length==2",10);
                await JS("$('levelNumber').value=2;$('readLevel').click()");
                await Until("$('filePreview').naturalWidth>0",40);
                await Shot("external");
                Log("external "+await JS("[$('levelInfo').textContent,$('filePreview').naturalWidth]"));
                await JS("$('closeBrowser').click()");
            }
            Log("render "+await JS("[current().levelName,current().png,current().mission,$('terrain').naturalWidth,$('terrain').naturalHeight]"));
            foreach(var kind in new [] {"record","png"}) {
                string ext=kind=="record" ? "json":kind;
                await JS("$('"+kind+"').click()");
                var dest=Path.Combine(folder,"out."+ext);
                for(int i=0;i<100 && (!File.Exists(dest)||new FileInfo(dest).Length==0);i++) await Task.Delay(150);
                if(!File.Exists(dest) || new FileInfo(dest).Length==0) throw new Exception("Missing "+ext);
            }
            await JS("location.reload()");
            await Task.Delay(800);
            await Until("pair() && current().w=="+w+" && current().seed===634546015 && $('terrain').naturalHeight=="+h+"*32",30);
            Log("reopened "+await JS("[current().file, state.length]"));
            if(mode=="mini"){
                await JS("$('settings').click();$('remix').click()");
                await Until("!!params().source && pending && !fetching && !waiting && !$('showUnits').disabled",30);
                await JS("$('generate').click()");
                await Until("!busy && pair() && timeline.length==2 && current().edition==1",40);
                await JS("$('dismiss').click();$('strip').dispatchEvent(new WheelEvent('wheel',{deltaY:120,bubbles:true,cancelable:true}))");
                await Until("cursor==1 && current().edition==0 && $('strip').children[1].classList.contains('on') && $('terrain').getAttribute('src')===current().png",5);
                Log("wheel down "+await JS("[current().levelName,cursor,current().terrain]"));
                await Shot("wheel");
                await JS("$('library').dispatchEvent(new WheelEvent('wheel',{deltaY:-120,bubbles:true,cancelable:true}))");
                await Until("cursor==0 && current().edition==1 && $('strip').children[0].classList.contains('on')",5);
                Log("wheel up "+await JS("[current().levelName,cursor,current().terrain]"));
            }
            Close();
        } catch(Exception ex) {
            Fail(ex.ToString());

            Close();
        }
    }
}
