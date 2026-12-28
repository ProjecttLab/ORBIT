// Voice offers are local, single-use and separate from editable chat plans.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Net;
using System.Speech.Synthesis;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Win32;

sealed partial class OrbitWindow {
    bool readBack=true, afterWake, askBeforeOpening;
    string chosenVoice="";
    SpeechSynthesizer narrator;
    Prompt utterance;
    TaskCompletionSource<bool> spoken, held;
    TaskCompletionSource<string> answer;
    int sequence;
    bool conversing;
    readonly Timer expiry=new Timer {Interval=12000};
    readonly JavaScriptSerializer codec=new JavaScriptSerializer();

    void InitConversation() {
        expiry.Tick+=(s,e)=>{expiry.Stop();if(answer!=null)answer.TrySetResult("timeout");};
        if(test)return;
        try {
            readBack=!Option("DraftOnly");
            askBeforeOpening=Option("AskBeforeOpening");
            chosenVoice=Registry.GetValue(@"HKEY_CURRENT_USER\"+VoiceKey,"Speaker","") as string ?? "";
        } catch(Exception) {}
    }

    SpeechSynthesizer Speaker() {
        if(narrator==null) {
            narrator=new SpeechSynthesizer();
            narrator.SpeakCompleted+=(s,e)=>OnUi(()=>{
                if(e.Prompt==utterance && spoken!=null)
                    spoken.TrySetResult(!e.Cancelled && e.Error==null);
            });
        }
        return narrator;
    }

    void VoiceChoices() {
        try {
            var names=Speaker().GetInstalledVoices().Where(v=>v.Enabled)
                .Select(v=>v.VoiceInfo.Name).ToArray();
            if(!names.Contains(chosenVoice)) chosenVoice="";
            Send("speakers:"+codec.Serialize(new {names=names,selected=chosenVoice}));
        } catch(Exception) {Send("error:Install a Windows speech voice to hear ORBIT.");}
    }

    void SelectSpeaker(string name) {
        if(conversing)return;
        try {
            if(name!="" && !Speaker().GetInstalledVoices().Any(v=>v.Enabled && v.VoiceInfo.Name==name))return;
            chosenVoice=name;
            if(!test)Registry.SetValue(@"HKEY_CURRENT_USER\"+VoiceKey,"Speaker",name);
            VoiceChoices();
        } catch(Exception) {Send("error:Windows could not save that voice.");}
    }

    void ConfigureSpeaker(SpeechSynthesizer speaker) {
        speaker.SetOutputToDefaultAudioDevice();
        var voices=speaker.GetInstalledVoices().Where(v=>v.Enabled).Select(v=>v.VoiceInfo).ToArray();
        var selected=voices.FirstOrDefault(v=>v.Name==chosenVoice)
            ?? voices.FirstOrDefault(v=>v.Culture.TwoLetterISOLanguageName=="en");
        if(selected!=null)speaker.SelectVoice(selected.Name);
    }

    async Task<Dictionary<string,string>> VoiceRequest(string operation,string text,string key) {
        using(var client=new WebClient()) {
            client.Proxy=null;
            client.Encoding=Encoding.UTF8;
            client.Headers["Origin"]=home.GetLeftPart(UriPartial.Authority);
            client.Headers["X-Orbit"]=home.Fragment.Substring(1);
            client.Headers[HttpRequestHeader.ContentType]="application/json";
            var task=client.UploadStringTaskAsync(new Uri(home,"/api/assistant-voice-"+operation),
                codec.Serialize(new {text=text,token=key}));
            if(await Task.WhenAny(task,Task.Delay(9000))!=task) {
                client.CancelAsync();
                throw new TimeoutException();
            }
            var response=codec.Deserialize<Dictionary<string,object>>(await task);
            if(!response.ContainsKey("value"))throw new InvalidOperationException();
            if(operation!="plan")return new Dictionary<string,string>();
            return codec.ConvertToType<Dictionary<string,string>>(response["value"]);
        }
    }

    async void DropOffer(string key) {
        try {await VoiceRequest("drop",null,key);}catch(Exception){}
    }

    bool WorkerControl(string command) {
        if(worker==null || workMode!="wake")return false;
        try {
            worker.StandardInput.WriteLine(command);
            worker.StandardInput.Flush();
            return true;
        } catch(Exception) {return false;}
    }

    bool Current(int id) {
        return id==sequence && conversing && wakeEnabled && !locked && !suspended && !closing;
    }

    async Task SpeakLine(int id,string sentence) {
        if(!Current(id))throw new OperationCanceledException();
        Indicator("readback");
        if(ring!=null)ring.Refine();
        var speaker=Speaker();
        ConfigureSpeaker(speaker);
        spoken=new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
        utterance=new Prompt(sentence);
        speaker.SpeakAsync(utterance);
        var done=spoken.Task;
        if(await Task.WhenAny(done,Task.Delay(22000))!=done || !await done || !Current(id))
            throw new OperationCanceledException();
        spoken=null;
        utterance=null;
    }

    void CancelConversation(bool resume) {
        afterWake=false;
        if(!conversing)return;
        ++sequence;
        conversing=false;
        expiry.Stop();
        if(answer!=null)answer.TrySetResult("cancel");
        if(held!=null)held.TrySetResult(false);
        if(spoken!=null)spoken.TrySetResult(false);
        answer=null; held=null; spoken=null; utterance=null;
        try {if(narrator!=null)narrator.SpeakAsyncCancelAll();}catch(Exception){}
        ReleaseMic();
        if(!resume || useWindows || !WorkerControl("wake")) {
            StopWorker();
            if(resume)ResumeWake();
        }
    }

    // Discard worker events queued before the microphone was closed.
    bool ConversationEvent(string msg) {
        if(!conversing)return false;
        if(msg=="micError" || msg=="packError")return false;
        if(msg=="held" && held!=null)held.TrySetResult(true);
        if(msg=="confirmReady" && answer!=null)ConfirmationReady();
        if(msg.StartsWith("decision:") && answer!=null)answer.TrySetResult(msg.Substring(9));
        return true;
    }

    void ConfirmationReady() {
        if(answer==null || !conversing)return;
        Indicator("confirming");
        if(ring!=null)ring.Confirm();
    }

    void FinalWords(string words) {
        bool talk=afterWake && wakeEnabled && readBack && !locked && !suspended && !test;
        afterWake=false;
        if(!talk) {Send("dictation:"+words);return;}
        Send("heardText:"+words);
        Converse(words);
    }

    // Never request a launch until narration has completed successfully.
    static async Task<bool> ReadLaunch(string target,bool ask,Func<string,Task> speak,Func<Task<bool>> approve) {
        if(ask) {
            await speak("I heard, open "+target+". Say yes confirm, or cancel.");
            if(!await approve())return false;
        }
        await speak("Opening "+target+".");
        return true;
    }

    async Task<bool> AskBeforeLaunch(int id) {
        if(!Current(id))return false;
        answer=new TaskCompletionSource<string>(TaskCreationOptions.RunContinuationsAsynchronously);
        var response=answer.Task;
        expiry.Start();
        if(useWindows)Mic(false,true);
        else if(!WorkerControl("confirm"))throw new InvalidOperationException();
        string choice=await response;
        if(!Current(id))return false;
        expiry.Stop();
        answer=null;
        if(useWindows)ReleaseMic();
        if(choice=="approve")return true;
        await SpeakLine(id,choice=="cancel"?"Cancelled.":"I didn't hear confirmation. Cancelled.");
        return false;
    }

    async void Converse(string words) {
        if(conversing)return;
        conversing=true;
        int id=++sequence;
        string key=null;
        bool review=false;
        try {
            Indicator("readback");
            if(ring!=null)ring.Refine();
            if(!useWindows) {
                held=new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
                var wait=held.Task;
                if(!WorkerControl("hold") || await Task.WhenAny(wait,Task.Delay(4500))!=wait || !await wait)
                    throw new InvalidOperationException();
                if(!Current(id))return;
                held=null;
            }
            var plan=await VoiceRequest("plan",words,null);
            plan.TryGetValue("token",out key);
            if(!Current(id))return;
            string target;
            if(String.IsNullOrEmpty(key) || !plan.TryGetValue("target",out target)) {
                review=true;
                string repeat=words.Length<=140?"I heard, "+words+". ":"";
                await SpeakLine(id,repeat+"Please review this in Orbit.");
                return;
            }
            bool proceed=await ReadLaunch(target,askBeforeOpening,
                line=>SpeakLine(id,line),()=>AskBeforeLaunch(id));
            if(!proceed || !Current(id))return;
            string launchKey=key;
            key=null;
            bool failed=false;
            try {await VoiceRequest("run",null,launchKey);}catch(Exception) {failed=true;}
            if(failed) {
                await SpeakLine(id,"I couldn't open "+target+". Check the app installation.");
                return;
            }
            if(Current(id))Send("notice:Sent to Windows · Open "+target);
        } catch(Exception) {
            if(Current(id)) {
                review=true;
                Send("notice:Voice action unavailable. Check your Windows voice, microphone and app installation.");
            }
        } finally {
            if(Current(id)) {
                if(review)Send("dictation:"+words);
                else if(ring!=null)ring.Dismiss();
                CancelConversation(true);
            }
            if(key!=null)DropOffer(key);
        }
    }
}
