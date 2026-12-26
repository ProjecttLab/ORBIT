// Local Windows integration. Web content never gets a microphone permission.
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Media;
using System.Runtime.InteropServices;
using System.Speech.Recognition;
using System.Speech.Synthesis;
using System.Windows.Forms;

sealed partial class OrbitWindow {
    [DllImport("user32.dll")]
    static extern bool RegisterHotKey(IntPtr window, int id, uint modifiers, uint key);
    [DllImport("user32.dll")]
    static extern bool UnregisterHotKey(IntPtr window, int id);

    const int Shortcut=987;
    readonly Timer reminders=new Timer {Interval=10000};
    NotifyIcon trayIcon;
    ContextMenuStrip trayMenu;
    SpeechRecognitionEngine recognizer;
    SpeechSynthesizer voice;
    bool keepRunning, wakeEnabled, closing, registered, started;

    void Send(string value) {
        if (!closing && !IsDisposed && view.CoreWebView2!=null)
            view.CoreWebView2.PostWebMessageAsString(value);
    }

    void OnUi(Action call) {
        try {
            if (!closing && IsHandleCreated) BeginInvoke(new Action(()=>{
                if (!closing && !IsDisposed) call();
            }));
        } catch (InvalidOperationException) { }
    }

    void BringBack() {
        Show();
        if (WindowState==FormWindowState.Minimized) WindowState=FormWindowState.Normal;
        Activate();
        view.Focus();
        Send("focus");
    }

    void SetupAssistant() {
        if (started) {SendOptions();return;}
        started=true;
        Activated+=(s,e)=>{ if(!closing) SendOptions(); };
        trayMenu=new ContextMenuStrip();
        trayMenu.Items.Add("Show ORBIT",null,(s,e)=>BringBack());
        trayMenu.Items.Add("Dictate",null,(s,e)=>{BringBack();BeginDictation();});
        trayMenu.Items.Add("Voice && tray",null,(s,e)=>{BringBack();Send("openVoice");});
        trayMenu.Items.Add("Turn off microphone",null,(s,e)=>StopWake());
        trayMenu.Items.Add("Exit ORBIT",null,(s,e)=>{keepRunning=false; Close();});
        trayIcon=new NotifyIcon {Text="ORBIT",Icon=Icon,ContextMenuStrip=trayMenu,Visible=true};
        trayIcon.DoubleClick+=(s,e)=>BringBack();
        trayIcon.BalloonTipClicked+=(s,e)=>BringBack();
        registered=RegisterHotKey(Handle,Shortcut,0x4003,0x20);
        reminders.Tick+=(s,e)=>Send("tick");
        reminders.Start();
        InitVoice();
    }

    protected override void WndProc(ref Message msg) {
        if(msg.Msg==0x8085 && started && !closing) BringBack();
        if(msg.Msg==0x0312 && msg.WParam.ToInt32()==Shortcut && registered) BringBack();
        if(msg.Msg==0x0312 && msg.WParam.ToInt32()==TalkShortcut && talkRegistered) {BringBack();BeginDictation();}
        base.WndProc(ref msg);
    }

    protected override void OnFormClosing(FormClosingEventArgs args) {
        if(keepRunning && !closing && args.CloseReason==CloseReason.UserClosing) {
            args.Cancel=true;
            Hide();
            if(trayIcon!=null) trayIcon.ShowBalloonTip(3500,"ORBIT is still running","Use the tray icon to reopen or exit.",ToolTipIcon.Info);
            return;
        }
        closing=true;
        reminders.Stop();
        EndVoice();
        if(registered) UnregisterHotKey(Handle,Shortcut);
        if(trayIcon!=null) {trayIcon.Visible=false;trayIcon.Dispose();}
        if(trayMenu!=null) trayMenu.Dispose();
        ReleaseMic();
        if(voice!=null) voice.Dispose();
        base.OnFormClosing(args);
    }

    void ReleaseMic() {
        var previous=recognizer;
        recognizer=null;
        if(previous!=null) {
            try {previous.RecognizeAsyncCancel();} catch(InvalidOperationException){}
            previous.Dispose();
        }
        Send("idle");
    }

    void StopWake() {
        SetWake(false,false);
    }

    void Mic(bool wake) {
        StopWorker();
        ReleaseMic();
        Indicator("loading");
        try {
            if(voice!=null && voice.State==SynthesizerState.Speaking) voice.SpeakAsyncCancelAll();
            var english=SpeechRecognitionEngine.InstalledRecognizers().FirstOrDefault(r=>r.Culture.TwoLetterISOLanguageName=="en");
            if(english==null) throw new InvalidOperationException();
            var engine=new SpeechRecognitionEngine(english);
            recognizer=engine;
            if(wake) {
                var grammar=new GrammarBuilder();
                grammar.Culture=english.Culture;
                grammar.Append(new Choices("Hey Orbit","Hi Orbit","Okay Orbit"));
                engine.LoadGrammar(new Grammar(grammar));
                engine.SpeechRecognized+=(s,e)=>{
                    if(e.Result.Confidence<0.53) return;
                    OnUi(()=>{
                        if(engine!=recognizer || !wakeEnabled || (voice!=null && voice.State==SynthesizerState.Speaking))return;
                        BringBack();
                        Send("heardWake");
                        Mic(false);
                        SystemSounds.Asterisk.Play();
                    });
                };
            } else {
                engine.LoadGrammar(new DictationGrammar());
                engine.InitialSilenceTimeout=TimeSpan.FromSeconds(8);
                engine.BabbleTimeout=TimeSpan.FromSeconds(12);
                engine.EndSilenceTimeout=TimeSpan.FromSeconds(1);
            }
            int lastLevel=0;
            engine.AudioLevelUpdated+=(s,e)=>{
                int now=Environment.TickCount;
                if(unchecked((uint)(now-lastLevel))<180)return;
                lastLevel=now;
                OnUi(()=>{if(engine==recognizer) Send("level:"+e.AudioLevel);});
            };
            engine.RecognizeCompleted+=(s,e)=>OnUi(()=>{
                if(engine!=recognizer) return;
                if(e.Error!=null || e.Cancelled || wake) {
                    VoiceFault("Windows speech stopped. Check microphone access.",true);
                    return;
                }
                string words=e.Result==null?"":e.Result.Text;
                ReleaseMic();
                if(words.Length>0) Send("dictation:"+words.Substring(0,Math.Min(4000,words.Length)));
                else Send("notice:No speech detected. Try again.");
                if(wakeEnabled) ResumeWake();else Indicator("off");
            });
            engine.SetInputToDefaultAudioDevice();
            engine.RecognizeAsync(wake?RecognizeMode.Multiple:RecognizeMode.Single);
            if(wake) {
                Indicator("armed");
                Send("wakeOn");
                if(trayIcon!=null)trayIcon.Text="ORBIT - listening for Hey Orbit";
            } else {Indicator("dictating");Send("listen");}
        } catch(Exception) {
            VoiceFault("Windows speech is unavailable. Check your microphone and English speech pack, or use offline Hey Orbit.",false);
        }
    }

    void Say(string text) {
        SilenceForPlayback();
        try {
            if(voice==null) {
                voice=new SpeechSynthesizer();
                voice.SetOutputToDefaultAudioDevice();
                voice.SpeakCompleted+=(s,e)=>OnUi(()=>{
                    if(voice.State==SynthesizerState.Ready) PlaybackDone();
                });
            }
            voice.SpeakAsyncCancelAll();
            voice.SpeakAsync(text.Substring(0,Math.Min(2200,text.Length)));
            Send("speaking");
        } catch(Exception) {
            PlaybackDone();
            Send("error:Speech output is unavailable. Check Windows voices and audio.");
        }
    }

    void AssistantMessage(string value) {
        if(VoiceMessage(value))return;
        if(value.StartsWith("say:")) Say(value.Substring(4));
        else if(value=="quiet") {if(voice!=null)voice.SpeakAsyncCancelAll();PlaybackDone();}
        else if(value=="reminder" && trayIcon!=null) {
            SystemSounds.Exclamation.Play();
            trayIcon.ShowBalloonTip(6000,"ORBIT reminder","Open ORBIT to see your reminder.",ToolTipIcon.Info);
        }
    }

    static int Capture() {
        try {
            var bounds=Screen.PrimaryScreen.Bounds;
            using(var image=new Bitmap(bounds.Width,bounds.Height))
            using(var canvas=Graphics.FromImage(image))
            using(var data=new MemoryStream()) {
                canvas.CopyFromScreen(bounds.Location,Point.Empty,bounds.Size);
                image.Save(data,ImageFormat.Png);
                data.Position=0;
                using(var output=Console.OpenStandardOutput()) data.CopyTo(output);
            }
            return 0;
        } catch(Exception) {return 1;}
    }
}
