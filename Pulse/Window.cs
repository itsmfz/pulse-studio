using System;
using System.IO;
using System.Drawing;
using System.Windows.Forms;
using System.Text;
using System.Threading.Tasks;
using System.Runtime.InteropServices;
using Microsoft.Web.WebView2.WinForms;
using Microsoft.Web.WebView2.Core;

class PulseWindow : Form {
    readonly WebView2 web = new WebView2();
    const string Home = "https://pulse.invalid/index.html";
    readonly bool check;
    bool closing;

    [DllImport("user32.dll")]
    static extern bool SetProcessDPIAware();

    [DllImport("user32.dll")]
    static extern bool ReleaseCapture();

    [DllImport("user32.dll")]
    static extern IntPtr SendMessage(IntPtr hwnd, int message, IntPtr wParam, IntPtr lParam);

    protected override CreateParams CreateParams {
        get {
            var cp = base.CreateParams;
            cp.Style |= 0x00040000 | 0x00020000 | 0x00010000; // resize, minimize, maximize
            return cp;
        }
    }

    protected override void WndProc(ref Message message) {
        // Extend the content into the frame while retaining native resize behavior.
        if (message.Msg == 0x0083 && message.WParam != IntPtr.Zero) {
            message.Result = IntPtr.Zero;
            return;
        }
        base.WndProc(ref message);
    }

    void ToggleMaximize() {
        MaximizedBounds = Screen.FromHandle(Handle).WorkingArea;
        WindowState = WindowState == FormWindowState.Maximized ? FormWindowState.Normal : FormWindowState.Maximized;
    }

    void WindowCommand(string message) {
        if (message == "window:minimize") WindowState = FormWindowState.Minimized;
        else if (message == "window:maximize") ToggleMaximize();
        else if (message == "window:close") Close();
        else if (message == "window:drag" && MouseButtons == MouseButtons.Left) {
            ReleaseCapture();
            SendMessage(Handle, 0x00A1, new IntPtr(2), IntPtr.Zero);
        } else if (message.StartsWith("window:resize:") && MouseButtons == MouseButtons.Left && WindowState == FormWindowState.Normal) {
            string edge = message.Substring("window:resize:".Length);
            var hit = new System.Collections.Generic.Dictionary<string, int> {
                {"left",10}, {"right",11}, {"top",12}, {"top-left",13},
                {"top-right",14}, {"bottom",15}, {"bottom-left",16}, {"bottom-right",17}
            };
            int code;
            if (hit.TryGetValue(edge, out code)) {
                ReleaseCapture();
                SendMessage(Handle, 0x00A1, new IntPtr(code), IntPtr.Zero);
            }
        }
    }

    [DllImport("dwmapi.dll")]
    static extern int DwmSetWindowAttribute(IntPtr hwnd, int attribute, ref int value, int size);

    protected override void OnHandleCreated(EventArgs e) {
        base.OnHandleCreated(e);
        try {
            // Let Windows draw accessible caption buttons and resize borders.
            int dark = 1;
            if (DwmSetWindowAttribute(Handle, 20, ref dark, sizeof(int)) != 0)
                DwmSetWindowAttribute(Handle, 19, ref dark, sizeof(int));
            // COLORREF uses 0x00BBGGRR. Unsupported attributes are ignored.
            int caption = ColorTranslator.ToWin32(Color.FromArgb(19, 20, 23));
            int text = ColorTranslator.ToWin32(Color.FromArgb(244, 245, 247));
            DwmSetWindowAttribute(Handle, 35, ref caption, sizeof(int));
            DwmSetWindowAttribute(Handle, 36, ref text, sizeof(int));
        } catch (DllNotFoundException) {
            // Older Windows keeps the standard title bar.
        } catch (EntryPointNotFoundException) {
            // Older Windows keeps the standard title bar.
        }
    }

    [STAThread]
    static void Main(string[] args) {
        SetProcessDPIAware();
        Application.EnableVisualStyles();
        Console.SetIn(new StreamReader(Console.OpenStandardInput(),new UTF8Encoding(false)));
        Console.SetOut(new StreamWriter(Console.OpenStandardOutput(),new UTF8Encoding(false)){AutoFlush=true});
        Application.Run(new PulseWindow(args.Length > 0 && args[0] == "--check"));
    }

    PulseWindow(bool test) {
        check = test;
        Text = "Pulse Studio";
        FormBorderStyle = FormBorderStyle.None;
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        BackColor = Color.FromArgb(14,15,18);
        StartPosition = FormStartPosition.CenterScreen;
        var area = Screen.PrimaryScreen.WorkingArea;
        Size = new Size(Math.Min(1456, area.Width - 28), Math.Min(940, area.Height - 30));
        MinimumSize = new Size(940,655);
        if (check) {
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.Manual;
            Location = new Point(-5000, -5000);
            ClientSize = new Size(1360, 850);
        }
        web.DefaultBackgroundColor = BackColor;
        web.Dock = DockStyle.Fill;
        Controls.Add(web);
        Resize += (s,e) => {
            if (web.CoreWebView2 != null)
                web.CoreWebView2.PostWebMessageAsString("{\"kind\":\"window\",\"maximized\":" + (WindowState == FormWindowState.Maximized ? "true" : "false") + "}");
        };
        Shown += async (s,e) => await LoadUI();
        FormClosing += (s,e) => {
            if (!closing && !check && web.CoreWebView2 != null && e.CloseReason == CloseReason.UserClosing) {
                e.Cancel = true;
                Console.WriteLine("{\"op\":\"close\"}");
            }
        };
    }

    async Task LoadUI() {
        try {
            string profile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                           "Pulse Studio","WebView");
            if (check) profile = Path.Combine(Path.GetTempPath(), "Pulse-UI-tests");
            var env = await CoreWebView2Environment.CreateAsync(null, profile);
            await web.EnsureCoreWebView2Async(env);
            var core = web.CoreWebView2;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.IsStatusBarEnabled = false;
            core.Settings.IsZoomControlEnabled = false;
            core.Settings.AreBrowserAcceleratorKeysEnabled = false;
            core.SetVirtualHostNameToFolderMapping("pulse.invalid",
                Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "dist"), CoreWebView2HostResourceAccessKind.Deny);
            core.NavigationStarting += (s,e) => { if(e.Uri != Home) e.Cancel = true; };
            core.NewWindowRequested += (s,e) => e.Handled = true;
            core.PermissionRequested += (s,e) => e.State = CoreWebView2PermissionState.Deny;
            core.WebMessageReceived += (s,e) => {
                if(e.Source != Home) return;
                var message = e.TryGetWebMessageAsString();
                if (message.StartsWith("window:")) {
                    WindowCommand(message);
                } else if (message == "drop") {
                    foreach (var obj in e.AdditionalObjects) {
                        var file = obj as CoreWebView2File;
                        if (file != null) Console.WriteLine("file:" + file.Path);
                    }
                } else if (!message.Contains("\n") && !message.Contains("\r")) {
                    Console.WriteLine(message);
                }
            };
            core.Navigate(Home);
            var input = Console.In;
            while (!IsDisposed) {
                var line = await Task.Run(() => input.ReadLine());
                if (line == null || line == "close") break;
                if (check && line.StartsWith("capture:")) {
                    using (var file = File.Create(line.Substring(8)))
                        await core.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,file);
                    Console.WriteLine("captured");
                } else if (check && line == "small") {
                    ClientSize = new Size(968,645);
                } else if (line == "activate") Activate();
                else if (line.StartsWith("{")) core.PostWebMessageAsString(line);
            }
        } catch(Exception ex) {
            Console.Error.WriteLine(ex.ToString());
            Environment.ExitCode = 1;
        }
        closing = true;
        Close();
    }
}

