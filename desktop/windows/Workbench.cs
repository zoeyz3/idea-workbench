using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal sealed class Workbench : Form {
    const string Host = "workbench.invalid";
    const string Page = "https://" + Host + "/index.html";
    readonly WebView2 view = new WebView2 { Dock = DockStyle.Fill, AllowExternalDrop = false };
    readonly SemaphoreSlim queue = new SemaphoreSlim(1, 1);
    Process engine;
    StreamWriter input;
    bool ready, quitting;
    TaskCompletionSource<bool> flush;

    [STAThread]
    static void Main() {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        bool first;
        using (var wake = new EventWaitHandle(false, EventResetMode.AutoReset, @"Local\IdeaWorkbench.Wake", out first)) {
            if (!first) { wake.Set(); return; }
            using (var app = new Workbench())
            using (var timer = new System.Windows.Forms.Timer { Interval = 300 }) {
                timer.Tick += (s, e) => {
                    if (!wake.WaitOne(0)) return;
                    if (app.WindowState == FormWindowState.Minimized) app.WindowState = FormWindowState.Normal;
                    app.Activate();
                    if (app.ready) app.view.CoreWebView2.ExecuteScriptAsync("macTick();void 0");
                };
                timer.Start();
                Application.Run(app);
            }
        }
    }

    Workbench() {
        Text = "灵感工作台";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        BackColor = Color.FromArgb(14, 13, 24);
        view.DefaultBackgroundColor = BackColor;
        StartPosition = FormStartPosition.CenterScreen;
        var area = Screen.PrimaryScreen.WorkingArea;
        MinimumSize = new Size(Math.Min(800, area.Width), Math.Min(560, area.Height));
        Size = new Size(Math.Min(area.Width * 92 / 100, 1500), Math.Min(area.Height * 91 / 100, 980));
        Controls.Add(view);
        Shown += Start;
        FormClosing += BeforeClose;
        FormClosed += (s,e) => {
            if (engine == null) return;
            try {
                input?.Close();
                if (!engine.WaitForExit(1200)) engine.Kill();
            } catch (Exception) { /* Already closed */ }
            engine.Dispose();
        };
    }

    async void Start(object sender, EventArgs args) {
        try {
            CoreWebView2Environment.SetLoaderDllFolderPath(Runtime.Root);
            var data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                    "IdeaWorkbench", "WebView2");
            var env = await CoreWebView2Environment.CreateAsync(null, data);
            if (IsDisposed) return;
            await view.EnsureCoreWebView2Async(env);
            if (IsDisposed) return;
            var core = view.CoreWebView2;
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.AreBrowserAcceleratorKeysEnabled = false;
            core.Settings.IsPasswordAutosaveEnabled = false;
            core.Settings.IsGeneralAutofillEnabled = false;
            core.Settings.IsStatusBarEnabled = false;
            core.Settings.IsWebMessageEnabled = true;
            core.SetVirtualHostNameToFolderMapping(Host, Path.Combine(Runtime.Root, "ui"),
                                                   CoreWebView2HostResourceAccessKind.Deny);
            core.NavigationStarting += (s,e) => {
                e.Cancel = e.Uri != Page;
                if (!e.Cancel) ready = false;
            };
            core.PermissionRequested += (s,e) => e.State = CoreWebView2PermissionState.Deny;
            core.DownloadStarting += (s,e) => e.Cancel = true;
            core.NewWindowRequested += (s,e) => {
                e.Handled = true;
                Uri link;
                if (!e.IsUserInitiated || core.Source != Page || !Uri.TryCreate(e.Uri, UriKind.Absolute, out link)
                    || link.Scheme != "https" || link.UserInfo.Length != 0) return;
                try { Process.Start(new ProcessStartInfo(link.AbsoluteUri) { UseShellExecute = true }); }
                catch (Exception) { MessageBox.Show(this, "无法打开原文，请检查默认浏览器。"); }
            };
            core.NavigationCompleted += (s,e) => {
                ready = e.IsSuccess && core.Source == Page;
                if (!ready && !IsDisposed) MessageBox.Show(this, "界面载入失败，请完整解压后启动。");
            };
            core.WebMessageReceived += OnMessage;
            if (!File.Exists(Path.Combine(Runtime.Root, "ui", "index.html"))) throw new FileNotFoundException();
            engine = Runtime.Start(new[] { "--desktop-pipe" }, true);
            // Python emits only JSON on stdout. Drain stderr without persisting any user input.
            engine.BeginErrorReadLine();
            input = new StreamWriter(engine.StandardInput.BaseStream, Runtime.Utf8) { AutoFlush = true };
            core.Navigate(Page);
        } catch (WebView2RuntimeNotFoundException) {
            if (IsDisposed) return;
            if (MessageBox.Show(this, "需要 Microsoft Edge WebView2 运行时。打开微软官方下载页？",
                  Text, MessageBoxButtons.YesNo) == DialogResult.Yes) {
                try { Process.Start("https://developer.microsoft.com/microsoft-edge/webview2/"); } catch (Exception) {}
            }
            Close();
        } catch (Exception err) {
            if (IsDisposed) return;
            MessageBox.Show(this, "无法启动，请检查解压目录和 WebView2 运行时。\n" + err.GetType().Name, Text);
            Close();
        }
    }

    async Task<string> Request(string body) {
        if (body.IndexOfAny(new[] {'\r', '\n'}) >= 0) throw new InvalidDataException();
        await queue.WaitAsync();
        try {
            await input.WriteLineAsync(body);
            var reply = await engine.StandardOutput.ReadLineAsync();
            if (reply == null) throw new EndOfStreamException();
            return reply;
        } finally { queue.Release(); }
    }

    async void OnMessage(object sender, CoreWebView2WebMessageReceivedEventArgs e) {
        if (e.Source != Page || view.CoreWebView2.Source != Page) return;
        string data;
        try { data = e.TryGetWebMessageAsString(); } catch (Exception) { return; }
        if (data == "saved" || data == "unsaved") {
            flush?.TrySetResult(data == "saved");
            return;
        }
        if (data == null || data.Length < 37 || !Guid.TryParseExact(data.Substring(0,36), "D", out _)) return;
        string id = data.Substring(0,36), body = data.Substring(37), reply = "";
        try {
            switch (data[36]) {
                case 'C':
                    Clipboard.SetText(body);
                    reply = "true";
                    break;
                case 'E':
                    using (var dialog = new SaveFileDialog { FileName = "灵感工作台.json",
                            Filter = "JSON (*.json)|*.json", DefaultExt = "json", AddExtension = true }) {
                        reply = "false";
                        if (dialog.ShowDialog(this) == DialogResult.OK &&
                            Path.GetExtension(dialog.FileName).Equals(".json", StringComparison.OrdinalIgnoreCase)) {
                            File.WriteAllText(dialog.FileName, body, Runtime.Utf8);
                            reply = "true";
                        }
                    }
                    break;
                case 'R': reply = await Request(body); break;
                default: return;
            }
        } catch (Exception) { reply = ""; }
        if (!IsDisposed && !view.IsDisposed && view.CoreWebView2?.Source == Page)
            view.CoreWebView2.PostWebMessageAsString(id + reply);
    }

    async void BeforeClose(object sender, FormClosingEventArgs e) {
        if (quitting || !ready) return;
        e.Cancel = true;
        if (flush != null) return;
        flush = new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
        view.Enabled = false;
        bool saved = false;
        try {
            view.CoreWebView2.PostWebMessageAsString("flush");
            saved = await Task.WhenAny(flush.Task, Task.Delay(12000)) == flush.Task && await flush.Task;
        } catch (Exception) {}
        if (IsDisposed) return;
        view.Enabled = true;
        if (saved || MessageBox.Show(this, "还没有确认所有修改都已保存，仍要退出吗？", Text,
                MessageBoxButtons.YesNo, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) == DialogResult.Yes) {
            quitting = true;
            BeginInvoke(new Action(Close));
        }
        flush = null;
    }
}
