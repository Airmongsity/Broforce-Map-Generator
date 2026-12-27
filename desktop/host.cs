using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: System.Reflection.AssemblyTitle("BroGen Structure 0.3.0 RC1")]
[assembly: System.Reflection.AssemblyProduct("BroGen Structure 0.3.0 RC1")]
[assembly: System.Reflection.AssemblyVersion("0.3.0.1")]
[assembly: System.Reflection.AssemblyInformationalVersion("Structure 0.3.0 RC1")]

namespace BroGen {
    static class Program {
        [STAThread]
        static void Main() {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new Studio());
        }
    }

    public class Studio : Form {
        readonly string home = AppDomain.CurrentDomain.BaseDirectory;
        readonly string data = Path.Combine(Environment.GetFolderPath(
            Environment.SpecialFolder.LocalApplicationData), "BroGen-Structure");
        protected readonly WebView2 view = new WebView2();
        protected readonly Process engine = new Process();
        readonly Label notice = new Label();
        Uri origin;
        bool stopping, closed;
        string error = "";
        FileStream instance;

        public Studio() {
            Text = "BroGen   ·   Broforce 地图生成器    Structure 0.3.0 RC1";
            Icon = Icon.ExtractAssociatedIcon(Path.Combine(home, "BroGen.exe"));
            StartPosition = FormStartPosition.CenterScreen;
            MinimumSize = new Size(880, 610);
            Size screen = Screen.PrimaryScreen.WorkingArea.Size;
            Size = new Size(Math.Min(screen.Width, 1540), Math.Min(screen.Height, 960));
            if (screen.Width <= 1540 || screen.Height <= 960) WindowState = FormWindowState.Maximized;
            BackColor = Color.FromArgb(17, 20, 24);
            notice.Text = "BROGEN    /    正在启动本地地图工作台…";
            notice.Dock = DockStyle.Fill;
            notice.Font = new Font("Microsoft YaHei UI", 14, FontStyle.Bold);
            notice.ForeColor = Color.FromArgb(255, 193, 78);
            notice.TextAlign = ContentAlignment.MiddleCenter;
            view.Dock = DockStyle.Fill;
            view.DefaultBackgroundColor = BackColor;
            Controls.Add(view);
            Controls.Add(notice);
            notice.BringToFront();
        }

        string LocalPath(string setting, string fallback) {
            string file = Path.Combine(home, setting + ".path");
            if (!File.Exists(file)) return fallback;
            string value = File.ReadAllText(file, Encoding.UTF8).Trim();
            if (value.Length == 0) return fallback;
            return Path.GetFullPath(Path.Combine(home, value));
        }

        static async void Drain(StreamReader output) {
            try { while (await output.ReadLineAsync() != null) { } }
            catch (IOException) { }
            catch (ObjectDisposedException) { }
        }

        async Task StartEngine() {
            string workspace = LocalPath("workspace", Path.Combine(data, "workspace"));
            string renderer = LocalPath("renderer", null);
            var p = new ProcessStartInfo(Path.Combine(home, "runtime", "python.exe"),
                "-I -B -X utf8 -u desktop.py");
            p.WorkingDirectory = Path.Combine(home, "app");
            p.UseShellExecute = false;
            p.CreateNoWindow = true;
            p.RedirectStandardOutput = p.RedirectStandardError = p.RedirectStandardInput = true;
            p.StandardErrorEncoding = p.StandardOutputEncoding = Encoding.UTF8;
            p.EnvironmentVariables["BROGEN_WORKSPACE"] = workspace;
            p.EnvironmentVariables["BROGEN_STRUCTURE"] = "cpu";
            p.EnvironmentVariables.Remove("BFC_RENDER_DIR");
            if (!String.IsNullOrEmpty(renderer)) {
                foreach (string file in new [] { ".bfc-runtime", "bfcrender.py", "bfc.py", @"runtime\Broforce_beta.exe" })
                    if (!File.Exists(Path.Combine(renderer, file)))
                        throw new IOException("完整渲染器配置无效，请检查 renderer.path。\n" + renderer);
                p.EnvironmentVariables["BFC_RENDER_DIR"] = renderer;
            }
            engine.StartInfo = p;
            engine.ErrorDataReceived += (s, e) => {
                if (!String.IsNullOrEmpty(e.Data)) {
                    string lines = error + e.Data + "\n";
                    error = lines.Substring(Math.Max(0, lines.Length - 1600));
                    try { File.AppendAllText(Path.Combine(data, "engine.log"), e.Data + Environment.NewLine); }
                    catch (IOException) { }
                }
            };
            engine.Start();
            engine.BeginErrorReadLine();
            var ready = engine.StandardOutput.ReadLineAsync();
            if (await Task.WhenAny(ready, Task.Delay(35000)) != ready)
                throw new TimeoutException("本机生成器启动超时。");
            if (!Uri.TryCreate(await ready, UriKind.Absolute, out origin) ||
                 origin.Scheme != "http" || origin.Host != "127.0.0.1")
                throw new IOException("无法启动本机生成器。\n" + error);
            Drain(engine.StandardOutput);
            engine.Exited += (s, e) => {
                if (!IsDisposed && IsHandleCreated) BeginInvoke(new Action(() => {
                    if (closed) return;
                    closed = true;
                    if (engine.ExitCode != 0 && !stopping) Fail("生成器意外关闭。\n" + error);
                    Close();
                }));
            };
            engine.EnableRaisingEvents = true;
        }

        bool Ours(string uri) {
            Uri u;
            return Uri.TryCreate(uri, UriKind.Absolute, out u)
                && u.Scheme == origin.Scheme && u.Authority == origin.Authority;
        }

        protected virtual void Fail(string message) {
            MessageBox.Show(this, message, "BroGen", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }

        protected virtual string ChoosePath(string name) {
            using (var dlg = new SaveFileDialog()) {
                dlg.FileName = name;
                string suffix = Path.GetExtension(name);
                dlg.Filter = "BroGen (*" + suffix + ")|*" + suffix;
                dlg.DefaultExt = suffix.TrimStart('.');
                dlg.OverwritePrompt = true;
                dlg.RestoreDirectory = true;
                return dlg.ShowDialog(this) == DialogResult.OK ? dlg.FileName : null;
            }
        }

        void Save(object sender, CoreWebView2DownloadStartingEventArgs e) {
            var op = e.DownloadOperation;
            string name = Path.GetFileName(e.ResultFilePath);
            var hold = e.GetDeferral();
            e.Handled = true;
            BeginInvoke(new Action(() => {
                try {
                    if (!Ours(op.Uri) || !System.Text.RegularExpressions.Regex.IsMatch(name, @"\.(bfc|png|json)$")) {
                        e.Cancel = true;
                        return;
                    }
                    string path = ChoosePath(name);
                    if (path == null) { e.Cancel = true; return; }
                    e.ResultFilePath = path;
                    op.StateChanged += (s, a) => {
                        if (op.State == CoreWebView2DownloadState.Interrupted && !stopping)
                            Fail("导出失败，请检查保存位置。\n" + op.InterruptReason);
                    };
                } catch (Exception ex) {
                    e.Cancel = true;
                    Fail(ex.Message);
                } finally { hold.Complete(); }
            }));
        }

        protected override async void OnShown(EventArgs e) {
            base.OnShown(e);
            try {
                Directory.CreateDirectory(data);
                try {
                    instance = new FileStream(Path.Combine(data, "studio.lock"),
                        FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.None);
                } catch (IOException) { throw new IOException("BroGen 已在运行，请切换到现有窗口。"); }
                await StartEngine();
                if (stopping || closed) return;
                var env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(data, "WebView2"));
                if (stopping || closed) return;
                await view.EnsureCoreWebView2Async(env);
                if (stopping || closed) return;
                var app = view.CoreWebView2;
                app.Settings.AreDevToolsEnabled = false;
                app.Settings.AreDefaultContextMenusEnabled = false;
                app.Settings.AreBrowserAcceleratorKeysEnabled = false;
                app.Settings.IsStatusBarEnabled = false;
                app.Settings.IsZoomControlEnabled = false;
                app.Settings.IsPasswordAutosaveEnabled = false;
                app.Settings.IsGeneralAutofillEnabled = false;
                app.Settings.AreHostObjectsAllowed = false;
                app.Settings.IsWebMessageEnabled = true;
                app.WebMessageReceived += (s, a) => {
                    if (Ours(a.Source) && a.WebMessageAsJson == "\"levels\"") {
                        try {
                            Process.Start(new ProcessStartInfo(Path.Combine(home, "Levels")) {
                                UseShellExecute = true
                            });
                        } catch (Exception ex) { Fail(ex.Message); }
                    }
                };
                app.Settings.IsSwipeNavigationEnabled = false;
                app.NewWindowRequested += (s, a) => a.Handled = true;
                app.NavigationStarting += (s, a) => a.Cancel = !Ours(a.Uri);
                app.PermissionRequested += (s, a) => {
                    // All exports still require a separate user-selected destination.
                    a.SavesInProfile = false;
                    a.State = Ours(a.Uri) && a.PermissionKind == CoreWebView2PermissionKind.MultipleAutomaticDownloads
                            ? CoreWebView2PermissionState.Allow : CoreWebView2PermissionState.Deny;
                };
                app.DownloadStarting += Save;
                app.NavigationCompleted += (s, a) => {
                    if (!a.IsSuccess && !stopping) {
                        Fail("工作台加载失败。\n" + a.WebErrorStatus); Close(); return;
                    }
                    notice.Hide();
                    view.Focus();
                };
                app.Navigate(origin.AbsoluteUri);
            } catch (WebView2RuntimeNotFoundException) {
                Fail("请先安装 Microsoft Edge WebView2 Runtime (x64)，然后重新启动 BroGen。");
                Close();
            } catch (Exception ex) {
                if (!stopping && !closed) { Fail(ex.Message); Close(); }
            }
        }

        protected override void OnFormClosing(FormClosingEventArgs e) {
            base.OnFormClosing(e);
            if (!closed && stopping && e.CloseReason != CloseReason.WindowsShutDown) {
                e.Cancel = true;
                return;
            }
            if (!closed && !stopping) {
                stopping = true;
                try {
                    if (!engine.HasExited) {
                        engine.StandardInput.Close();
                        if (engine.EnableRaisingEvents && e.CloseReason != CloseReason.WindowsShutDown) {
                            notice.Text = "正在完成保存并退出…";
                            notice.Show();
                            notice.BringToFront();
                            view.Enabled = false;
                            e.Cancel = true;
                            return;
                        }
                    }
                } catch (InvalidOperationException) { }
                  catch (IOException) { }
            }
        }

        protected override void OnFormClosed(FormClosedEventArgs e) {
            closed = true;
            view.Dispose();
            engine.Dispose();
            if (instance != null) instance.Dispose();
            base.OnFormClosed(e);
        }
    }
}
