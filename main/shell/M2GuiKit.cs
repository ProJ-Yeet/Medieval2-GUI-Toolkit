// The toolkit in a window of its own (phase 145). It starts the server hidden, shows its
// pages with WebView2, the engine of Edge that Windows brings along, and ends it again.
// Everything the toolkit does is in the server and its pages; nothing of it is in here.
//
//   <folder>\M2 GUI-Kit.exe     this
//   <folder>\toolkit\           a release as it is in the zip; its own updater replaces what is in it
//
// What the server says to a window, and how it ends, is in app.py (--window) and startup.py.
// Built by dev/release/build_shell.py with the compiler that is part of Windows, so: C# 5.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Runtime.Versioning;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: AssemblyTitle("M2 GUI-Kit")]
[assembly: AssemblyProduct("M2 GUI-Kit")]
[assembly: AssemblyDescription("Medieval 2 GUI Toolkit")]
[assembly: AssemblyCompany("ProJ-Yeet")]
[assembly: AssemblyCopyright("GPL-3.0")]
[assembly: AssemblyVersion("0.1.0.0")]
[assembly: TargetFramework(".NETFramework,Version=v4.8")]

static class Program
{
    public static string App, Data, Own;      // the toolkit, the user's data, what only this window keeps
    public static Point? At;                  // --at X,Y: there, without taking the focus or opening a browser, for the tests

    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h, int cmd);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);

    [STAThread]
    static void Main(string[] args)
    {
        string root = Path.GetDirectoryName(Application.ExecutablePath);
        App = Path.Combine(root, "toolkit");
        Data = Environment.GetEnvironmentVariable("UT_DATA_DIR");
        Own = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "M2 GUI-Kit");
        for (int i = 0; i + 1 < args.Length; i++)
        {
            if (args[i] == "--data") { Data = Path.GetFullPath(args[++i]); Own = Path.Combine(Data, "window"); }
            else if (args[i] == "--at") { string[] p = args[++i].Split(','); At = new Point(int.Parse(p[0]), int.Parse(p[1])); }
        }
        // not AppData, which a Store copy would lose with the program, and not Documents, which OneDrive carries off
        if (string.IsNullOrEmpty(Data)) Data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "M2 GUI-Kit");
        Directory.CreateDirectory(Data);
        Directory.CreateDirectory(Own);

        byte[] h = SHA256.Create().ComputeHash(Encoding.UTF8.GetBytes((root + "|" + Data).ToLowerInvariant()));
        bool first;
        using (new Mutex(true, "M2GuiKit-" + BitConverter.ToString(h, 0, 8), out first))
        {
            if (!first) { ShowTheOther(); return; }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new MainWindow());
        }
    }

    static void ShowTheOther()
    {
        Process me = Process.GetCurrentProcess();
        foreach (Process p in Process.GetProcessesByName(me.ProcessName))
            if (p.Id != me.Id && p.MainWindowHandle != IntPtr.Zero)
            {
                if (IsIconic(p.MainWindowHandle)) ShowWindow(p.MainWindowHandle, 9);
                SetForegroundWindow(p.MainWindowHandle);
            }
    }

    // The window's few words, in the language the pages are in: their catalogues hold them as shell.*
    static string catalogue;
    public static string T(string key, string english)
    {
        try
        {
            if (catalogue == null)
            {
                string settings = Path.Combine(Data, "settings.json");
                Match lang = Regex.Match(File.Exists(settings) ? File.ReadAllText(settings) : "", "\"ui_lang\"\\s*:\\s*\"([A-Za-z-]+)\"");
                string file = Path.Combine(App, "web\\i18n\\" + (lang.Success ? lang.Groups[1].Value : "en") + ".json");
                catalogue = File.Exists(file) ? File.ReadAllText(file, Encoding.UTF8) : "";
            }
            Match m = Regex.Match(catalogue, "\"" + Regex.Escape(key) + "\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"");
            if (m.Success) return Regex.Unescape(m.Groups[1].Value);
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
        return english;
    }

    public static void OpenOutside(string address)
    {
        Uri u;
        if (!Uri.TryCreate(address, UriKind.Absolute, out u) || (u.Scheme != "http" && u.Scheme != "https" && u.Scheme != "mailto")) return;
        if (At.HasValue) File.AppendAllText(Path.Combine(Own, "outside.txt"), u.AbsoluteUri + "\n");   // a test opens no browser
        else Process.Start(u.AbsoluteUri);
    }
}

// One window with a page in it: the toolkit itself, or a unit, a building or a guide opened from it.
class PageWindow : Form
{
    public readonly WebView2 View = new WebView2();
    protected CoreWebView2Environment Env;
    protected Func<int> Port;
    FormBorderStyle border;
    FormWindowState state;

    public PageWindow(Size size)
    {
        Text = "M2 GUI-Kit";
        Icon = System.Drawing.Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        BackColor = Color.FromArgb(20, 23, 27);
        ClientSize = size;
        View.Dock = DockStyle.Fill;
        View.DefaultBackgroundColor = BackColor;
        Controls.Add(View);
        if (Program.At.HasValue) { StartPosition = FormStartPosition.Manual; Location = Program.At.Value; }
    }

    protected override bool ShowWithoutActivation { get { return Program.At.HasValue; } }

    bool Ours(string address)
    {
        Uri u;
        if (!Uri.TryCreate(address, UriKind.Absolute, out u)) return false;
        return u.Scheme == "blob" || u.Scheme == "about" || u.Scheme == "data" || (u.Host == "127.0.0.1" && u.Port == Port());
    }

    public async Task Prepare(CoreWebView2Environment env, Func<int> port)
    {
        Env = env;
        Port = port;
        await View.EnsureCoreWebView2Async(env);
        CoreWebView2 core = View.CoreWebView2;
        core.DocumentTitleChanged += delegate { if (core.DocumentTitle.Length > 0) Text = core.DocumentTitle; };
        core.WindowCloseRequested += delegate { Close(); };
        core.ContainsFullScreenElementChanged += delegate { Fullscreen(core.ContainsFullScreenElement); };
        core.NavigationStarting += (s, e) =>
        {
            if (Ours(e.Uri)) return;
            e.Cancel = true;
            Program.OpenOutside(e.Uri);
        };
        core.NewWindowRequested += async (s, e) =>
        {
            e.Handled = true;
            if (!Ours(e.Uri)) { Program.OpenOutside(e.Uri); return; }
            CoreWebView2Deferral wait = e.GetDeferral();
            try
            {
                var child = new PageWindow(new Size(1200, 800));
                child.Show();
                await child.Prepare(Env, Port);
                e.NewWindow = child.View.CoreWebView2;
            }
            finally { wait.Complete(); }
        };
    }

    void Fullscreen(bool on)
    {
        if (on)
        {
            border = FormBorderStyle;
            state = WindowState;
            WindowState = FormWindowState.Normal;     // a maximized window keeps clear of the taskbar
            FormBorderStyle = FormBorderStyle.None;
            WindowState = FormWindowState.Maximized;
        }
        else
        {
            WindowState = FormWindowState.Normal;
            FormBorderStyle = border;
            WindowState = state;
        }
    }
}

class MainWindow : PageWindow
{
    // app.py's codes for a server that ended (startup.py)
    const int Quit = 0, Running = 6, Restarting = 7, Updating = 8;
    const int FirstPort = 18990;

    readonly Label words = new Label();
    readonly Button again = new Button();
    readonly LinkLabel link = new LinkLabel();
    readonly string saidFile, placeFile;
    int port, serverPid;
    bool closing;

    public MainWindow() : base(new Size(1400, 900))
    {
        saidFile = Path.Combine(Program.Own, "server.json");
        placeFile = Path.Combine(Program.Own, "place.txt");
        RestorePlace();
        words.Dock = DockStyle.Fill;
        words.TextAlign = ContentAlignment.MiddleCenter;
        words.ForeColor = Color.FromArgb(200, 204, 210);
        words.Font = new Font("Segoe UI", 12f);
        words.Padding = new Padding(60);
        again.Text = Program.T("shell.again", "Start again");
        again.ForeColor = words.ForeColor;
        again.FlatStyle = FlatStyle.Flat;
        again.Font = words.Font;
        again.Dock = DockStyle.Bottom;
        again.Height = 48;
        again.Click += async delegate { await Run(); };
        link.LinkColor = Color.FromArgb(200, 165, 90);
        link.Font = words.Font;
        link.TextAlign = ContentAlignment.MiddleCenter;
        link.Dock = DockStyle.Bottom;
        link.Height = 48;
        link.Text = Program.T("shell.get_webview", "Get it from Microsoft");
        link.LinkClicked += delegate { Program.OpenOutside("https://developer.microsoft.com/microsoft-edge/webview2/consumer/"); };
        Controls.Add(words);
        Controls.Add(link);
        Controls.Add(again);
        Say(Program.T("shell.starting", "Starting\u2026"));
        Shown += async delegate { await Run(); };
        FormClosing += delegate { closing = true; SavePlace(); Hide(); StopServer(); };
    }

    // ---- what is shown while there is no page
    void Say(string text, bool failed = false, bool noWebView = false)
    {
        words.Text = text;
        again.Visible = failed;
        link.Visible = noWebView;
        View.Visible = false;
        words.Visible = true;
        words.BringToFront();
    }

    void ShowPage()
    {
        words.Visible = again.Visible = link.Visible = false;
        View.Visible = true;
    }

    // ---- the server: started, followed over a restart and an update, and told to stop
    async Task Run()
    {
        try
        {
            Say(Program.T("shell.starting", "Starting\u2026"));
            File.Delete(saidFile);
            Process first = StartServer();
            if (View.CoreWebView2 == null)
            {
                CoreWebView2Environment env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(Program.Own, "WebView2"));
                await Prepare(env, () => port);
                View.CoreWebView2.NavigationCompleted += async (s, e) =>
                {
                    if (e.IsSuccess) { ShowPage(); return; }
                    if (View.Visible || e.WebErrorStatus == CoreWebView2WebErrorStatus.OperationCanceled) return;
                    await Task.Delay(500);           // Windows refuses a connection now and then (WinError 10013)
                    if (!closing && !View.Visible && !again.Visible) View.CoreWebView2.Navigate(Home);
                };
            }
            await Follow(first);
        }
        catch (WebView2RuntimeNotFoundException) { StopServer(); Say(Program.T("shell.no_webview", "This window needs Microsoft Edge WebView2, which this PC does not have."), true, true); }
        catch (Exception e) { if (!closing) Say(e.Message, true); }
    }

    string Home { get { return "http://127.0.0.1:" + port + "/"; } }

    Process StartServer()
    {
        var si = new ProcessStartInfo(Path.Combine(Program.App, "runtime\\pythonw.exe"),
            "app.py --port " + FirstPort + " --window " + Process.GetCurrentProcess().Id + " \"" + saidFile + "\"");
        si.WorkingDirectory = Program.App;
        si.UseShellExecute = false;
        si.CreateNoWindow = true;
        si.EnvironmentVariables["UT_DATA_DIR"] = Program.Data;
        return Process.Start(si);
    }

    async Task Follow(Process first)
    {
        serverPid = 0;
        while (true)
        {
            // where the next server is, or why there is none
            string said = null;
            int code = -1, pid = 0;
            for (var waited = Stopwatch.StartNew(); ; await Task.Delay(100))
            {
                if (closing) return;
                said = Read();
                pid = Number(said, "pid");
                if (said != null && Has(said, "error")) { Say(Words(said, "error"), true); return; }
                if (pid != 0 && pid != serverPid && Number(said, "port") != 0) break;
                if (first != null && first.HasExited)
                {
                    code = first.ExitCode;
                    first = null;
                    if (code == Updating) { Say(Program.T("shell.updating", "Installing the update. This takes about a minute.")); waited.Restart(); }
                    else if (code != Restarting && code != Running) { Stopped(code); return; }
                }
                if (waited.Elapsed.TotalMinutes > 5) { Stopped(code); return; }
            }
            first = null;
            serverPid = pid;
            port = Number(said, "port");
            View.CoreWebView2.Navigate(Home);

            code = await Task.Run(() => WaitForEnd(pid));
            if (closing) return;
            if (code == Quit) { Close(); return; }
            if (code == Restarting) Say(Program.T("shell.restarting", "Restarting\u2026"));
            else if (code == Updating) Say(Program.T("shell.updating", "Installing the update. This takes about a minute."));
            else { said = Read(); if (said != null && Has(said, "error")) Say(Words(said, "error"), true); else Stopped(code); return; }
        }
    }

    void Stopped(int code)
    {
        Say(Program.T("shell.stopped", "The toolkit stopped by itself (code {code}). What happened is in {log}.")
            .Replace("{code}", code.ToString()).Replace("{log}", Path.Combine(Program.Data, "server.log")), true);
    }

    void StopServer()
    {
        if (serverPid == 0 || port == 0) return;
        try
        {
            var r = (HttpWebRequest)WebRequest.Create(Home + "api/quit");
            r.Proxy = null;
            r.Timeout = 1500;
            r.Method = "POST";
            r.ContentType = "application/json";
            using (Stream s = r.GetRequestStream()) s.Write(new byte[] { (byte)'{', (byte)'}' }, 0, 2);
            using (r.GetResponse()) { }
            Task.Run(() => WaitForEnd(serverPid)).Wait(4000);     // so the next start finds its port free
        }
        catch (WebException) { }                                  // it stops by itself once this process is gone
    }

    // ---- its file, one flat JSON object
    string Read()
    {
        try { return File.Exists(saidFile) ? File.ReadAllText(saidFile, Encoding.UTF8) : null; }
        catch (IOException) { return null; }                      // it is just being written
        catch (UnauthorizedAccessException) { return null; }
    }
    static bool Has(string json, string key) { return Regex.IsMatch(json, "\"" + key + "\"\\s*:\\s*\""); }
    static int Number(string json, string key)
    {
        Match m = Regex.Match(json ?? "", "\"" + key + "\"\\s*:\\s*(\\d+)");
        return m.Success ? int.Parse(m.Groups[1].Value) : 0;
    }
    static string Words(string json, string key)
    {
        return Regex.Unescape(Regex.Match(json, "\"" + key + "\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"").Groups[1].Value).Replace("\n", "\r\n");
    }

    // ---- the end of a process this one may not have started: a restart makes a new one
    [DllImport("kernel32.dll")] static extern IntPtr OpenProcess(uint access, bool inherit, int pid);
    [DllImport("kernel32.dll")] static extern uint WaitForSingleObject(IntPtr h, uint ms);
    [DllImport("kernel32.dll")] static extern bool GetExitCodeProcess(IntPtr h, out int code);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);

    static int WaitForEnd(int pid)
    {
        IntPtr h = OpenProcess(0x100000 | 0x1000, false, pid);    // SYNCHRONIZE, QUERY_LIMITED_INFORMATION
        if (h == IntPtr.Zero) return -1;
        try
        {
            int code;
            WaitForSingleObject(h, 0xFFFFFFFF);
            return GetExitCodeProcess(h, out code) ? code : -1;
        }
        finally { CloseHandle(h); }
    }

    // ---- where the window was
    void RestorePlace()
    {
        if (Program.At.HasValue) return;
        StartPosition = FormStartPosition.CenterScreen;
        try
        {
            string[] p = File.ReadAllText(placeFile).Split(' ');
            var r = new Rectangle(int.Parse(p[0]), int.Parse(p[1]), int.Parse(p[2]), int.Parse(p[3]));
            if (!SystemInformation.VirtualScreen.Contains(r.Left + 80, r.Top + 10)) return;     // that screen is not there now
            StartPosition = FormStartPosition.Manual;
            Bounds = r;
            if (p[4] == "max") WindowState = FormWindowState.Maximized;
        }
        catch (IOException) { }
        catch (FormatException) { }
        catch (IndexOutOfRangeException) { }
    }
    void SavePlace()
    {
        Rectangle r = WindowState == FormWindowState.Normal ? Bounds : RestoreBounds;
        try { File.WriteAllText(placeFile, r.Left + " " + r.Top + " " + r.Width + " " + r.Height + (WindowState == FormWindowState.Maximized ? " max" : " normal")); }
        catch (IOException) { }
    }
}
