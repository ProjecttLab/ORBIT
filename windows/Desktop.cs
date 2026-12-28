// Native Windows shell. Only the bundled ORBIT page can load in the WebView.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using System.Threading.Tasks;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

sealed partial class OrbitWindow : Form {
    [DllImport("shell32.dll", CharSet=CharSet.Unicode)]
    static extern int SetCurrentProcessExplicitAppUserModelID(string name);
    readonly WebView2 view = new WebView2();
    readonly Uri home;
    readonly bool test, atLogin;
    readonly Timer timeout = new Timer { Interval = 45000 };
    int result = 1;
    string stage = "Starting WebView2";

    OrbitWindow(Uri url, bool smoke, bool startup) {
        home = url;
        test = smoke;
        atLogin = startup;
        if(atLogin) {
            Opacity=0;
        }
        Text = "ORBIT";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        StartPosition = FormStartPosition.CenterScreen;
        MinimumSize = new Size(720, 520);
        Width = Math.Min(1240,Screen.PrimaryScreen.WorkingArea.Width);
        Height = Math.Min(840,Screen.PrimaryScreen.WorkingArea.Height);
        BackColor = Color.FromArgb(11,13,18);
        view.DefaultBackgroundColor = BackColor;
        view.Dock = DockStyle.Fill;
        view.AllowExternalDrop = false;
        Controls.Add(view);
        timeout.Tick += (s,e) => Fail("ORBIT did not finish starting. "+stage);
        Shown += Initialize;
    }

    void Fail(string reason) {
        timeout.Stop();
        if (!test) MessageBox.Show(reason,"ORBIT",MessageBoxButtons.OK,MessageBoxIcon.Error);
        else File.WriteAllText(Path.Combine(Path.GetTempPath(),"orbit-smoke-error.txt"),reason);
        result = 1;
        keepRunning=false;
        Close();
    }

    static async Task CheckLaunchSequence() {
        // Simulate the audio completion signal while the main window is hidden.
        var audio=new TaskCompletionSource<bool>();
        string said="";
        var direct=ReadLaunch("Brave",false,line=>{said+=line;return audio.Task;},
            ()=>{throw new InvalidOperationException("Unexpected confirmation");});
        if(direct.IsCompleted || said!="Opening Brave.")
            throw new InvalidOperationException("Readback was skipped or repeated");
        audio.SetResult(true);
        if(!await direct)throw new InvalidOperationException("Readback did not allow launch");

        string order="";
        Func<string,Task> speak=line=>{order+=line.StartsWith("Opening ")?"open":"ask";return Task.FromResult(true);};
        bool cancelled=await ReadLaunch("WhatsApp",true,speak,()=>{order+="no";return Task.FromResult(false);});
        if(cancelled || order!="askno")throw new InvalidOperationException("Cancellation was ignored");
        order="";
        bool approved=await ReadLaunch("WhatsApp",true,speak,()=>{order+="yes";return Task.FromResult(true);});
        if(!approved || order!="askyesopen")throw new InvalidOperationException("Incorrect confirmation order");
    }

    async void Initialize(object sender, EventArgs args) {
        try {
            timeout.Start();
            var folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "ORBIT", test ? "WebViewTest" : "WebView");
            var env = await CoreWebView2Environment.CreateAsync(null,folder);
            await view.EnsureCoreWebView2Async(env);
            if (IsDisposed) return;
            var core = view.CoreWebView2;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.IsStatusBarEnabled = false;
            core.Settings.AreBrowserAcceleratorKeysEnabled = false;
            core.Settings.IsGeneralAutofillEnabled = false;
            core.Settings.IsPasswordAutosaveEnabled = false;
            core.NavigationStarting += (s,e) => {
                Uri target;
                if (!Uri.TryCreate(e.Uri,UriKind.Absolute,out target) ||
                    target.GetLeftPart(UriPartial.Authority)!=home.GetLeftPart(UriPartial.Authority))
                    e.Cancel = true;
            };
            core.NewWindowRequested += (s,e) => {
                e.Handled = true;
                if (e.Uri=="https://ollama.com/download/windows" || e.Uri=="https://cli.github.com/" ||
                    e.Uri=="https://docs.python.org/3/tutorial/" ||
                    e.Uri=="https://opendatastructures.org/ods-python/" ||
                    e.Uri=="https://www.sqlite.org/lang_select.html" ||
                    System.Text.RegularExpressions.Regex.IsMatch(e.Uri,@"^https://en\.wikipedia\.org/\?curid=\d+$"))
                    Process.Start(new ProcessStartInfo(e.Uri){UseShellExecute=true});
            };
            core.PermissionRequested += (s,e) => e.State = CoreWebView2PermissionState.Deny;
            stage="Loading ORBIT";
            core.NavigationCompleted += (s,e) => {
                if (!e.IsSuccess) Fail("Could not load the local app. "+e.WebErrorStatus.ToString());
                else if (stage=="Loading ORBIT") stage="Waiting for the local service";
            };
            core.WebMessageReceived += async (s,e) => {
                string value=e.TryGetWebMessageAsString();
                if (test && value.StartsWith("test-error")) {
                    stage=value;
                }
                if(!test && value!="ready" && value!="restart") {AssistantMessage(value);return;}
                if (value=="ready") {
                    if (test) {
                        SetupAssistant();
                        AssistantMessage("trayOn");
                        if(!keepRunning || trayIcon==null || !trayIcon.Visible) {Fail("Tray setup failed");return;}
                        AssistantMessage("trayOff");
                        stage="Testing wake indicator with the main window hidden";
                        Hide();
                        WorkerMessage("woke");
                        if(Visible) {Fail("Wake restored the main window");return;}
                        if(ring==null || !ring.Showing) {Fail("Wake did not show a native ring");return;}
                        if(ring.ShowInTaskbar) {Fail("Unexpected ring taskbar entry");return;}
                        if(ring.ContainsFocus) {Fail("Ring received keyboard focus");return;}
                        WorkerMessage("refining");
                        ring.Update();
                        ring.Confirm();
                        ring.Update();
                        if(ring.ContainsFocus || ring.Enabled) {Fail("Confirmation indicator took input");return;}
                        try {
                            await CheckLaunchSequence();
                            var offer=await VoiceRequest("plan","Open Brave",null);
                            if(offer["target"]!="Brave") {Fail("Incorrect voice target");return;}
                            await VoiceRequest("drop",null,offer["token"]);
                            var manual=await VoiceRequest("plan","Open Brave then open Word",null);
                            if(manual.Count!=0) {Fail("Multi-step voice request escaped manual review");return;}
                        } catch(Exception ex) {Fail("Hidden voice offer failed: "+ex.Message);return;}
                        afterWake=false;
                        ring.Finish(true);
                        ring.Update();
                        if(!ring.Enabled || ring.ContainsFocus || Visible) {Fail("Ready ring must allow review without taking focus");return;}
                        Indicator("off");
                        if(ring.Showing) {Fail("Wake indicator did not clear");return;}
                        Show();
                        stage="Testing greeting, offline Python roadmap, progress and reviewed project creation";
                        core.ExecuteScriptAsync(@"(() => {document.querySelector('#prompt').value='hello';
                        document.querySelector('#send').click();
                        let phase=0;
                        const poll=setInterval(()=>{
                          if(phase===0 && !submitting && document.querySelector('.reply')?.textContent.includes('Hello!')){
                            phase=1;
                            document.querySelector('#prompt').value='I want to learn Python';
                            document.querySelector('#send').click();
                          } else if(phase===1 && !submitting && document.querySelectorAll('.unit').length===10){
                            phase=2;
                            document.querySelector('.unit[open] [data-study=mark]').click();
                          } else if(phase===2 && document.querySelector('.roadmap progress')?.value===1){
                            phase=3;
                            document.querySelector('#prompt').value='Create a Python project called OrbitSmoke on Desktop';
                            document.querySelector('#send').click();
                          } else if(phase===3 && document.querySelector('#review')){
                            phase=4;
                            document.querySelector('[data-desk=run]').click();
                          } else if(phase===4 && document.querySelector('#transcript').textContent.includes('Created')){
                            clearInterval(poll); window.chrome.webview.postMessage('tested');
                          }
                        },100);})();");
                    } else {
                        timeout.Stop();
                        SetupAssistant();
                        if(atLogin) {
                            Hide();
                            Opacity=1;
                        }
                        result=0;
                    }
                } else if ((test && value=="tested") || (!test && value=="restart")) {
                    timeout.Stop();
                    result=0;
                    keepRunning=false;
                    BeginInvoke(new Action(Close));
                }
            };
            core.Navigate(home.AbsoluteUri);
        } catch (Exception ex) {
            if (!IsDisposed) Fail("ORBIT needs Microsoft Edge WebView2 Runtime. Install or repair it and try again.\n\n"+ex.Message);
        }
    }

    [STAThread] static int Main(string[] args) {
        if(args.Length==1 && args[0]=="--capture")return Capture();
        Uri url;
        if (args.Length<1 || !Uri.TryCreate(args[0],UriKind.Absolute,out url)
            || url.Scheme!="http" || url.Host!="127.0.0.1") return 2;
        SetCurrentProcessExplicitAppUserModelID("ProjecttLab.ORBIT.Desktop");
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        using (var window = new OrbitWindow(url,args.Length==2 && args[1]=="--smoke-test",args.Length==2 && args[1]=="--startup")){
            Application.Run(window);
            return window.result;
        }
    }
}
