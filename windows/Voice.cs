// Only the installed launcher can be registered for this user's sign-in.
// The speech worker uses private pipes. No browser microphone permission.
using System;
using System.Diagnostics;
using System.IO;
using System.Media;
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
    bool enhanced;
    bool InstallingSpeech { get { return workMode=="install" || workMode=="enhance"; } }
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
            Bit(readAloud),Bit(PackReady()),Bit(talkRegistered),Bit(useWindows),Bit(registered),Bit(LoginDisabledByWindows()),Bit(enhanced),Bit(EnhancedReady())));
        Send("voiceState:"+voiceState);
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
        if(test) {SendOptions();return;}
        talkRegistered=RegisterHotKey(Handle,TalkShortcut,0x4003,0x4D);
        try {
            keepRunning=Option("Tray") || (atLogin && !Option("TrayExplicit"));
            readAloud=Option("Read");
            useWindows=Option("Windows");
            wakeEnabled=Option("Wake");
            enhanced=Option("Enhanced") && EnhancedReady();
        } catch(Exception) {Send("error:Could not read voice preferences.");}
        retryVoice.Tick+=(s,e)=>{retryVoice.Stop();ResumeWake();};
        SystemEvents.SessionSwitch+=SessionChanged;
        SystemEvents.PowerModeChanged+=PowerChanged;
        SendOptions();
        if(wakeEnabled) ResumeWake();
    }

    void EndVoice() {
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
        if(closing || test || (locked || suspended) && mode!="install" && mode!="enhance")return;
        retryVoice.Stop();
        StopWorker();
        ReleaseMic();
        Indicator((mode=="install" || mode=="enhance")?mode:mode=="meter"?"meter":"loading");
        try {
            string dir=AppDomain.CurrentDomain.BaseDirectory;
            string extra=enhanced && (mode=="wake" || mode=="dictate")?" --enhanced":"";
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
        if(msg=="enhancing") {Indicator("enhance");return;}
        if(msg=="enhanced" || (msg=="installError" && workMode=="enhance")) {
            StopWorker();
            bool ok=msg=="enhanced" && EnhancedReady();
            enhanced=ok;
            SaveOption("Enhanced",ok);
            Indicator("off");
            SendOptions();
            ResumeWake();
            Send(ok?"notice:Enhanced English is ready.":"notice:Enhanced setup failed. Check internet and disk space, then try again.");
            return;
        }
        if(msg=="fallback") {
            enhanced=false;
            SaveOption("Enhanced",false);
            SendOptions();
            Send("notice:Could not load Moonshine. Using standard speech.");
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
        else if(msg=="woke") {BringBack();Send("heardWake");SystemSounds.Asterisk.Play();}
        else if(msg.StartsWith("level:")) {attempts=0; Send(msg);}
        else if(msg=="refining" || msg.StartsWith("alternate:") || msg.StartsWith("partial:") || msg.StartsWith("tested:") || msg.StartsWith("dictation:") || msg.StartsWith("notice:") ||
                msg.StartsWith("download:") || msg=="idle") Send(msg);
    }

    void ResumeWake() {
        if(!wakeEnabled || closing || locked || suspended || pausedForSpeech || InstallingSpeech)return;
        if(useWindows) Mic(true);
        else if(PackReady()) StartWorker("wake");
        else VoiceFault("The offline voice pack is missing. Choose Download & enable to restore it.",false);
    }

    void SetWake(bool enabled,bool windows) {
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

    bool VoiceMessage(string value) {
        if(value=="voiceInfo") SendOptions();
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
        else if(value=="cancelEnhance" && workMode=="enhance") {
            StopWorker();Indicator("off");SendOptions();ResumeWake();
        } else if(value=="enhanceOn" || value=="enhanceOff") {
            if(InstallingSpeech || voiceState=="dictating" || useWindows)return true;
            if(value=="enhanceOn" && !EnhancedReady()) {
                retryVoice.Stop();
                StartWorker("enhance");
            } else {
                enhanced=value=="enhanceOn";
                SaveOption("Enhanced",enhanced);
                StopWorker();Indicator("off");SendOptions();ResumeWake();
            }
        } else if(value=="dictate") BeginDictation();
        else if(value=="stopListening") {
            StopWorker();ReleaseMic();Indicator("off");ResumeWake();
        } else if(value=="testMic") StartWorker("meter");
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
