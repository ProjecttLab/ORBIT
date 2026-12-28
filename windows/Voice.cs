// Only the installed launcher can be registered for this user's sign-in.
// The speech worker uses private pipes. No browser microphone permission.
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Media;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;
using Microsoft.Win32;

sealed partial class OrbitWindow {
    const string RunKey=@"Software\Microsoft\Windows\CurrentVersion\Run";
    const string VoiceKey=@"Software\ProjecttLab\ORBIT\Voice";
    const string RunName="ProjecttLab.ORBIT";
    const int TalkShortcut=988;
    readonly Timer retryVoice=new Timer();
    Process worker;
    bool readAloud, talkRegistered, locked, suspended, pausedForSpeech, useWindows;
    bool enhanced, whisper;
    bool InstallingSpeech { get { return workMode=="install" || workMode=="enhance" || workMode=="whisper"; } }
    bool WhisperReady() {
        return PackReady() && File.Exists(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "ORBIT","Speech","whisper-base-en-1","ready"));
    }

    bool EnhancedReady() {
        return PackReady() && File.Exists(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "ORBIT","Speech","moonshine-en-1","ready"));
    }
    int attempts;
    string workMode="";
    string voiceState="off";

    bool PackReady() {
        return File.Exists(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "ORBIT","Speech","en-1","ready"));
    }

    bool Option(string name) {
        if(test) return false;
        return Object.Equals(Registry.GetValue(@"HKEY_CURRENT_USER\"+VoiceKey,name,0),1);
    }

    void SaveOption(string name,bool enabled) {
        if(test) return;
        try {
            Registry.SetValue(@"HKEY_CURRENT_USER\"+VoiceKey,name,enabled?1:0,RegistryValueKind.DWord);
        } catch(Exception) {Send("error:Windows could not save this choice for the next session.");}
    }

    static string StartupCommand() {
        string app=Registry.GetValue(@"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\App Paths\ORBIT.exe","",null) as string;
        if(String.IsNullOrEmpty(app) || !Path.IsPathRooted(app) || !File.Exists(app) ||
            !String.Equals(Path.GetFileName(app),"ORBIT.exe",StringComparison.OrdinalIgnoreCase))
            return null;
        return "\""+app+"\" --startup";
    }

    bool StartsAtLogin() {
        try {
            string cmd=StartupCommand();
            return cmd!=null && String.Equals(cmd,Registry.GetValue(@"HKEY_CURRENT_USER\"+RunKey,RunName,"") as string,StringComparison.OrdinalIgnoreCase);
        } catch(Exception) {return false;}
    }

    // Show a useful hint if Windows disabled the entry. Windows owns this flag.
    static bool LoginDisabledByWindows() {
        try {
            byte[] status=Registry.GetValue(@"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run",RunName,null) as byte[];
            return status!=null && status.Length>=4 && (status[0]==3 || status[0]==7);
        } catch(Exception) {return false;}
    }

    void SetLogin(bool enabled) {
        if(test) return;
        try {
            string cmd=StartupCommand();
            using(var key=Registry.CurrentUser.CreateSubKey(RunKey)) {
                if(enabled) {
                    if(cmd==null || cmd.Length>260) throw new InvalidOperationException();
                    key.SetValue(RunName,cmd,RegistryValueKind.String);
                } else key.DeleteValue(RunName,false);
            }
            if(StartsAtLogin()!=enabled) throw new InvalidOperationException();
            if(enabled) {keepRunning=true;SaveOption("Tray",true);}
        } catch(Exception) {Send("error:Could not change startup. Run ORBIT Setup for this Windows account and check Startup apps.");}
        SendOptions();
    }

    string Bit(bool value) {return value?"1":"0";}
    void SendOptions() {
        Send("options:"+String.Join(",",Bit(StartsAtLogin()),Bit(keepRunning),Bit(wakeEnabled),
            Bit(readAloud),Bit(PackReady()),Bit(talkRegistered),Bit(useWindows),Bit(registered),Bit(LoginDisabledByWindows()),Bit(enhanced),Bit(EnhancedReady()),Bit(readBack),Bit(whisper),Bit(WhisperReady()),Bit(askBeforeOpening)));
        Send("voiceState:"+voiceState);
    }

    VoiceRing ring;

    void HeardWake() {
        if(locked || suspended || closing)return;
        if(ring==null) {
            ring=new VoiceRing();
            ring.Click+=(s,e)=>{ring.Dismiss();BringBack();};
        }
        afterWake=true;
        ring.Listen();
        Send("heardWake");
        if(!test) SystemSounds.Asterisk.Play();
    }

    void SignalRing(string message) {
        if(ring==null || !ring.Showing)return;
        if(message=="refining")ring.Refine();
        else if(message.StartsWith("dictation:"))ring.Finish(true);
        else if(message.StartsWith("notice:") || message=="voiceState:fault")ring.Finish(false);
        else if(message=="voiceState:off" || message=="voiceState:paused")ring.Dismiss();
    }

    void Indicator(string state) {
        voiceState=state;
        if(trayIcon!=null && !closing)
            trayIcon.Text=state=="armed"?"ORBIT - listening for Hey Orbit":
                state=="dictating"?"ORBIT - listening to your command":
                state=="meter"?"ORBIT - testing microphone":
                state=="fault"?"ORBIT - check microphone":"ORBIT";
        Send("voiceState:"+state);
    }

    void InitVoice() {
        InitConversation();
        if(test) {SendOptions();return;}
        talkRegistered=RegisterHotKey(Handle,TalkShortcut,0x4003,0x4D);
        try {
            keepRunning=Option("Tray") || (atLogin && !Option("TrayExplicit"));
            readAloud=Option("Read");
            useWindows=Option("Windows");
            wakeEnabled=Option("Wake");
            whisper=Option("Whisper") && WhisperReady();
            enhanced=!whisper && Option("Enhanced") && EnhancedReady();
        } catch(Exception) {Send("error:Could not read voice preferences.");}
        retryVoice.Tick+=(s,e)=>{retryVoice.Stop();ResumeWake();};
        SystemEvents.SessionSwitch+=SessionChanged;
        SystemEvents.PowerModeChanged+=PowerChanged;
        SendOptions();
        if(wakeEnabled) ResumeWake();
    }

    void EndVoice() {
        CancelConversation(false);
        expiry.Dispose();
        if(narrator!=null)narrator.Dispose();
        if(ring!=null){ring.Dispose();ring=null;}
        if(!test) {
            SystemEvents.SessionSwitch-=SessionChanged;
            SystemEvents.PowerModeChanged-=PowerChanged;
        }
        if(talkRegistered) UnregisterHotKey(Handle,TalkShortcut);
        retryVoice.Stop();
        StopWorker();
    }

    void SessionChanged(object sender,SessionSwitchEventArgs args) {
        if(args.Reason!=SessionSwitchReason.SessionLock && args.Reason!=SessionSwitchReason.SessionUnlock)return;
        OnUi(()=>{locked=args.Reason==SessionSwitchReason.SessionLock;PowerState();});
    }

    void PowerChanged(object sender,PowerModeChangedEventArgs args) {
        if(args.Mode!=PowerModes.Suspend && args.Mode!=PowerModes.Resume)return;
        OnUi(()=>{suspended=args.Mode==PowerModes.Suspend;PowerState();});
    }

    void PowerState() {
        CancelConversation(false);
        if(InstallingSpeech)return;
        retryVoice.Stop();
        ReleaseMic();
        StopWorker();
        attempts=0;
        if(locked || suspended) {Indicator(wakeEnabled?"paused":"off");return;}
        if(wakeEnabled) {retryVoice.Interval=1800;retryVoice.Start();}
        else Indicator("off");
    }

    void StopWorker() {
        var p=worker;
        worker=null;
        workMode="";
        if(p==null)return;
        try {
            // Terminate only our own audio worker, even during a blocked device read.
            if(!p.HasExited)p.Kill();
        } catch(InvalidOperationException){} catch(System.ComponentModel.Win32Exception){}
        p.Dispose();
        Send("level:0");
        Send("idle");
    }

    void VoiceFault(string message,bool retry) {
        CancelConversation(false);
        StopWorker();
        ReleaseMic();
        Indicator("fault");
        if(retry && wakeEnabled && !locked && !suspended && attempts<3) {
            retryVoice.Interval=new int[]{3000,8000,20000}[attempts++];
            retryVoice.Start();
            message+=" Retrying automatically.";
        }
        Send("voiceError:"+message);
        if(!Visible && trayIcon!=null && !retryVoice.Enabled)
            trayIcon.ShowBalloonTip(4000,"ORBIT voice needs attention","Open Voice & tray to check the microphone.",ToolTipIcon.Warning);
    }

    void StartWorker(string mode) {
        if(closing || test || (locked || suspended) && mode!="install" && mode!="enhance" && mode!="whisper")return;
        retryVoice.Stop();
        StopWorker();
        ReleaseMic();
        Indicator((mode=="install" || mode=="enhance" || mode=="whisper")?mode:mode=="meter"?"meter":"loading");
        try {
            string dir=AppDomain.CurrentDomain.BaseDirectory;
            string extra="";
            if(mode=="wake" || mode=="dictate")extra=whisper?" --whisper":enhanced?" --enhanced":"";
            var p=new Process();
            p.StartInfo=new ProcessStartInfo(Path.Combine(dir,"python.exe"),"-I -u -X utf8 voice.py "+mode+extra) {
                WorkingDirectory=dir,UseShellExecute=false,CreateNoWindow=true,
                RedirectStandardInput=true,RedirectStandardOutput=true,
                RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8
            };
            p.OutputDataReceived+=(s,e)=>OnUi(()=>{
                if(worker!=p)return;
                if(e.Data==null) {
                    if(mode=="meter" || mode=="dictate") {StopWorker(); Indicator("off"); ResumeWake();}
                    else VoiceFault("The voice worker stopped. Check your microphone and retry.",true);
                } else WorkerMessage(e.Data);
            });
            p.ErrorDataReceived+=(s,e)=>{};
            worker=p;
            workMode=mode;
            p.Start();
            p.BeginOutputReadLine();
            p.BeginErrorReadLine();
        } catch(Exception) { VoiceFault("Voice could not start. Reinstall the latest ORBIT setup.",false); }
    }

    void WorkerMessage(string msg) {
        if(ConversationEvent(msg))return;
        if(msg.StartsWith("dictation:")) {FinalWords(msg.Substring(10));return;}
        if(msg=="idle" || msg=="armed")afterWake=false;
        if(msg=="enhancing") {Indicator(workMode=="whisper"?"whisper":"enhance");return;}
        if(msg=="enhanced" || (msg=="installError" && (workMode=="enhance" || workMode=="whisper"))) {
            bool wantWhisper=workMode=="whisper";
            bool ok=msg=="enhanced" && (wantWhisper?WhisperReady():EnhancedReady());
            StopWorker();
            if(ok) ChooseDecoder(wantWhisper,!wantWhisper);
            Indicator("off");
            SendOptions();
            ResumeWake();
            Send(ok?(wantWhisper?"notice:Whisper English is ready.":"notice:Enhanced English is ready."):
                "notice:Speech download failed. Check the connection and free space. Previous settings kept.");
            return;
        }
        if(msg=="fallback") {
            ChooseDecoder(false,false);
            SendOptions();
            Send("notice:Could not load the extra speech model. Using standard speech.");
            return;
        }
        if(msg=="installed") {
            StopWorker();
            if(!PackReady()){VoiceFault("The voice pack was not saved. Try again.",false);return;}
            SetWake(true,false);
        } else if(msg=="installError") VoiceFault("Voice pack download or verification failed. Check internet and free space or try Windows speech.",false);
        else if(msg=="packError") VoiceFault("The English voice pack could not load. Try Windows speech or reinstall the pack.",false);
        else if(msg=="micError") VoiceFault("No audio input. Check the default microphone and desktop app access in Windows.",true);
        else if(msg=="armed") { Indicator("armed");Send("wakeOn"); }
        else if(msg=="listen") {Indicator("dictating"); Send("listen");}
        else if(msg=="woke") HeardWake();
        else if(msg.StartsWith("level:")) {attempts=0; Send(msg);}
        else if(msg=="refining" || msg.StartsWith("alternate:") || msg.StartsWith("partial:") || msg.StartsWith("tested:") || msg.StartsWith("notice:") ||
                msg.StartsWith("download:") || msg=="idle") Send(msg);
    }

    void ResumeWake() {
        if(conversing || !wakeEnabled || closing || locked || suspended || pausedForSpeech || InstallingSpeech)return;
        if(useWindows) Mic(true);
        else if(PackReady()) StartWorker("wake");
        else VoiceFault("The offline voice pack is missing. Choose Download & enable to restore it.",false);
    }

    void SetWake(bool enabled,bool windows) {
        CancelConversation(false);
        attempts=0;
        retryVoice.Stop();
        StopWorker();
        ReleaseMic();
        wakeEnabled=enabled;
        useWindows=windows;
        SaveOption("Windows",windows);
        SaveOption("Wake",enabled);
        Indicator("off");
        SendOptions();
        if(enabled)ResumeWake();
        else Send("wakeOff");
    }

    void BeginDictation() {
        CancelConversation(false);
        if(InstallingSpeech || locked || suspended)return;
        if(pausedForSpeech || (voice!=null && voice.State==System.Speech.Synthesis.SynthesizerState.Speaking)) {
            pausedForSpeech=false;
            if(voice!=null)voice.SpeakAsyncCancelAll();
        }
        if(workMode=="wake" && worker!=null) {
            try {worker.StandardInput.WriteLine("dictate");worker.StandardInput.Flush();return;}
            catch(Exception) { StopWorker(); }
        }
        if(PackReady() && !useWindows) StartWorker("dictate");
        else Mic(false);
    }

    void SilenceForPlayback() {
        if(InstallingSpeech)return;
        pausedForSpeech=wakeEnabled;
        StopWorker();
        ReleaseMic();
        Indicator(wakeEnabled?"paused":"off");
    }
    void PlaybackDone() {
        Send("silent");
        if(!pausedForSpeech)return;
        pausedForSpeech=false;
        ResumeWake();
    }

    void OpenSoundPage(string page) {
        try {Process.Start(new ProcessStartInfo("ms-settings:"+page){UseShellExecute=true});}
        catch(Exception){Send("error:Open microphone permissions or Sound in Windows Settings.");}
    }

    void ChooseDecoder(bool useWhisper,bool useMoonshine) {
        whisper=useWhisper;
        enhanced=useMoonshine;
        SaveOption("Whisper",whisper);
        SaveOption("Enhanced",enhanced);
    }

    bool VoiceMessage(string value) {
        if(value=="voiceInfo") {SendOptions();VoiceChoices();}
        else if(value=="askBeforeOpeningOn" || value=="askBeforeOpeningOff") {
            // A change of mode never approves or downgrades an in-flight request.
            if(!conversing && !afterWake) {
                askBeforeOpening=value=="askBeforeOpeningOn";
                SaveOption("AskBeforeOpening",askBeforeOpening);
            }
            SendOptions();
        }
        else if(value=="readBackOn" || value=="readBackOff") {
            readBack=value=="readBackOn";
            SaveOption("DraftOnly",!readBack);
            if(!readBack && conversing) {CancelConversation(true);if(ring!=null)ring.Dismiss();}
            SendOptions();
        } else if(value.StartsWith("speaker:"))SelectSpeaker(value.Substring(8));
        else if(value=="sampleVoice") {
            if(!conversing && !InstallingSpeech && voiceState!="dictating")
                Say("Hello, I'm Orbit. This is the voice you will hear.");
        }
        else if(value=="stopListening") {
            CancelConversation(false);
            StopWorker();ReleaseMic();Indicator("off");ResumeWake();
        }
        else if(conversing && (value=="testMic" || value=="enhanceOn" || value=="enhanceOff" || value=="whisperOn" || value=="whisperOff" || value=="retryVoice" || value=="say"))return true;
        else if(value=="startupOn" || value=="startupOff") SetLogin(value=="startupOn");
        else if(value=="trayOn" || value=="trayOff") {
            keepRunning=value=="trayOn";SaveOption("Tray",keepRunning);SaveOption("TrayExplicit",true);SendOptions();
        } else if(value=="readOn" || value=="readOff") {
            readAloud=value=="readOn";SaveOption("Read",readAloud);SendOptions();
        } else if(value=="enableWake") {
            if(PackReady()) SetWake(true,false);
            else {SetWake(false,false); StartWorker("install");}
        } else if(value=="windowsWake") SetWake(true,true);
        else if(value=="disableWake") StopWake();
        else if(value=="cancelEnhance" && (workMode=="enhance" || workMode=="whisper")) {
            StopWorker();Indicator("off");SendOptions();ResumeWake();
        } else if(value=="enhanceOn" || value=="enhanceOff" || value=="whisperOn" || value=="whisperOff") {
            if(InstallingSpeech || voiceState=="dictating" || useWindows)return true;
            bool wantWhisper=value=="whisperOn";
            bool wantMoonshine=value=="enhanceOn";
            if((wantMoonshine && !EnhancedReady()) || (wantWhisper && !WhisperReady())) {
                retryVoice.Stop();
                StartWorker(wantWhisper?"whisper":"enhance");
            } else {
                ChooseDecoder(wantWhisper,wantMoonshine);
                StopWorker();Indicator("off");SendOptions();ResumeWake();
            }
        } else if(value=="dictate") BeginDictation();
        else if(value=="testMic") StartWorker("meter");
        else if(value=="retryVoice") {
            attempts=0;
            if(wakeEnabled)ResumeWake();else StartWorker("meter");
        } else if(value=="micSettings") OpenSoundPage("privacy-microphone");
        else if(value=="soundSettings") OpenSoundPage("sound");
        else if(value=="startupSettings") OpenSoundPage("startupapps");
        else return false;
        return true;
    }
}

// A small, non-activating indicator on the display under the pointer.
// No transcript is shown over other applications.
sealed class VoiceRing : NativeWindow, IDisposable {
    const int SizePx=80;
    const int ToolWindow=0x80, NoActivate=0x08000000;
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h,IntPtr after,int x,int y,int w,int height,uint flags);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h,int command);
    [DllImport("user32.dll")] static extern IntPtr GetFocus();
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll",EntryPoint="GetWindowLongW")] static extern int GetWindowLong(IntPtr h,int index);
    [DllImport("user32.dll")] static extern bool IsWindowEnabled(IntPtr h);
    [DllImport("user32.dll")] static extern bool EnableWindow(IntPtr h,bool enable);
    [DllImport("user32.dll")] static extern int SetWindowRgn(IntPtr h,IntPtr region,bool redraw);
    [DllImport("gdi32.dll")] static extern IntPtr CreateEllipticRgn(int left,int top,int right,int bottom);
    [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr h);
    [DllImport("user32.dll")] static extern bool ValidateRect(IntPtr h,IntPtr rect);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern bool SetWindowText(IntPtr h,string label);

    public bool Showing { get {return Handle!=IntPtr.Zero && IsWindowVisible(Handle);} }
    public bool ContainsFocus { get {return Handle!=IntPtr.Zero && (GetFocus()==Handle || GetForegroundWindow()==Handle);} }
    public bool ShowInTaskbar { get {return (GetWindowLong(Handle,-20)&ToolWindow)==0;} }
    public bool Enabled { get {return IsWindowEnabled(Handle);} }
    public event EventHandler Click;
    readonly Timer clock=new Timer { Interval=33 };
    readonly Stopwatch elapsed=new Stopwatch();
    readonly Bitmap frame=new Bitmap(SizePx,SizePx);
    Color light;
    int lifetime;
    bool ready;

    public VoiceRing() {
        // Use an unowned popup with no WinForms control activation or tab handling.
        CreateHandle(new CreateParams {
            Caption="ORBIT voice", Width=SizePx, Height=SizePx,
            Style=unchecked((int)0x88000000), // WS_POPUP | WS_DISABLED
            ExStyle=NoActivate | ToolWindow | 8 // WS_EX_TOPMOST
        });
        IntPtr shape=CreateEllipticRgn(1,1,SizePx-1,SizePx-1);
        if(SetWindowRgn(Handle,shape,false)==0)DeleteObject(shape);
        clock.Tick+=(s,e)=>{
            if(elapsed.ElapsedMilliseconds>=lifetime)Dismiss();
            else Update();
        };
    }
    public void Dismiss() {
        clock.Stop();
        if(Showing)ShowWindow(Handle,0);
    }
    public void Listen() {
        var area=Screen.FromPoint(Control.MousePosition).WorkingArea;
        ready=false;
        EnableWindow(Handle,false);
        SetLight(Color.FromArgb(63,208,255),75000,"Listening");
        // No activation, show window, preserve owner order.
        if(SetWindowPos(Handle,new IntPtr(-1),area.Right-SizePx-22,area.Top+22,
                        SizePx,SizePx,0x0010|0x0040|0x0200)) {
            clock.Start();
            Update();
        }
    }
    public void Confirm() {
        ready=false;
        EnableWindow(Handle,false);
        SetLight(Color.FromArgb(255,205,94),13000,"Say yes confirm or cancel");
    }
    public void Refine() {SetLight(Color.FromArgb(178,139,255),30000,"Refining speech");}
    public void Finish(bool ok) {
        ready=ok;
        EnableWindow(Handle,ok);
        SetLight(ok?Color.FromArgb(76,240,183):Color.FromArgb(255,185,80),
                 ok?10000:2500,ok?"Click to review draft":"Check voice input");
    }
    void SetLight(Color color,int duration,string label) {
        SetWindowText(Handle,"ORBIT · "+label);
        light=color;
        lifetime=duration;
        elapsed.Restart();
    }
    protected override void WndProc(ref Message message) {
        switch(message.Msg) {
        case 0x0021: message.Result=new IntPtr(3);return; // MA_NOACTIVATE
        case 0x0202: if(ready && Click!=null)Click(this,EventArgs.Empty);return;
        case 0x0020: Cursor.Current=ready?Cursors.Hand:Cursors.Default;message.Result=new IntPtr(1);return;
        case 0x0014: message.Result=new IntPtr(1);return;
        case 0x000F:
            ValidateRect(message.HWnd,IntPtr.Zero);
            Update();
            return;
        }
        base.WndProc(ref message);
    }
    public void Update() {
        if(!Showing)return;
        using(var buffer=Graphics.FromImage(frame)) {
            buffer.Clear(Color.FromArgb(10,16,31));
            PaintFrame(buffer);
        }
        using(var target=Graphics.FromHwnd(Handle))target.DrawImageUnscaled(frame,0,0);
    }
    void PaintFrame(Graphics g) {
        g.SmoothingMode=SmoothingMode.AntiAlias;
        float angle=(float)(elapsed.Elapsed.TotalSeconds*230.0-90.0);
        using(var rim=new Pen(Color.FromArgb(85,light),1.5f))g.DrawEllipse(rim,9,9,62,62);
        for(int j=0;j<2;j++) {
            var tint=j==0?light:Color.FromArgb(107,120,255);
            float head=angle+j*180;
            for(int i=0;i<26;i++){
                float a=head-5*(26-i);
                using(var halo=new Pen(Color.FromArgb(2+2*i,tint),11f))
                    g.DrawArc(halo,9,9,62,62,a,6);
                using(var edge=new Pen(Color.FromArgb(5+10*i,tint),2.8f))
                    g.DrawArc(edge,9,9,62,62,a,5.6f);
            }
            using(var dot=new Pen(Color.White,3f)){
                dot.EndCap=LineCap.Round;
                g.DrawArc(dot,9,9,62,62,head-5,5);
            }
        }
        using(var pen=new Pen(light,2.8f)) {
            pen.StartCap=pen.EndCap=LineCap.Round;
            if(ready)g.DrawLines(pen,new Point[]{new Point(29,40),new Point(37,48),new Point(52,32)});
            else {
                for(int i=-2;i<=2;i++) {
                    float h=4+(2-Math.Abs(i))*3+(float)Math.Sin(angle*0.053+i*1.4)*2;
                    g.DrawLine(pen,40+i*6,40-h,40+i*6,40+h);
                }
            }
        }
    }
    public void Dispose() {
        clock.Dispose();
        if(Handle!=IntPtr.Zero)DestroyHandle();
        frame.Dispose();
    }
}
