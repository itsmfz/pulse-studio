using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Collections.Generic;
using System.Reflection;
using System.Security.Cryptography;
using System.Windows.Forms;

// A private copy runs under <installation>/.pulse-update-*/ while Pulse exits.
class PulseUpdate {
    static readonly string stage = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
    static readonly string root = Path.GetDirectoryName(stage);
    static readonly string[] parts = {"_internal", "Review.html", "Pulse.exe"};

    static void Verify(FileStream input) {
        string name = Path.GetFileName(input.Name);
        if (!Regex.IsMatch(name, @"\APulse-Setup-\d+\.\d+\.\d+(-beta\.\d+)?(-unsigned)?\.exe\z"))
            throw new InvalidDataException("Unexpected update filename.");
        string digest;
        using (var sha = SHA256.Create())
            digest = BitConverter.ToString(sha.ComputeHash(input)).Replace("-", "").ToLowerInvariant();
        byte[] message = Encoding.UTF8.GetBytes("Pulse Studio Windows v1\n"+name+"\n"+digest);
        using (var key = new RSACryptoServiceProvider(new CspParameters(24)))
        using (var reader = new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("UpdatePublic"))) {
            key.PersistKeyInCsp = false;
            key.FromXmlString(reader.ReadToEnd());
            if (!key.VerifyData(message, CryptoConfig.MapNameToOID("SHA256"), File.ReadAllBytes(input.Name+".sig")))
                throw new InvalidDataException("Update signature invalid. Nothing was installed.");
        }
    }

    static void Move(string from, string to, string name) {
        string a = Path.Combine(from,name), b = Path.Combine(to,name);
        if (name=="_internal") Directory.Move(a,b);
        else File.Move(a,b);
    }

    static void Replace(string fresh) {
        string backup = Path.Combine(root,".pulse-previous-"+Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(backup);
        var saved = new Stack<string>();
        var installed = new Stack<string>();
        try {
            foreach(string part in parts) {
                Move(root,backup,part);
                saved.Push(part);
                Move(fresh,root,part);
                installed.Push(part);
            }
            Process.Start(new ProcessStartInfo(Path.Combine(root,"Pulse.exe")) {
                WorkingDirectory=root, UseShellExecute=false
            });
        } catch {
            while(installed.Count>0) Move(root,fresh,installed.Pop());
            while(saved.Count>0) Move(backup,root,saved.Pop());
            throw;
        }
    }

    [STAThread] static int Main(string[] args) {
        bool ready=false;
        try {
            if (args.Length==2 && args[0]=="--verify") {
                using(var pkg=File.OpenRead(args[1])) Verify(pkg);
                return 0;
            }
            if (args.Length!=2 || Path.GetFileName(args[0])!=args[0] ||
                !Path.GetFileName(stage).StartsWith(".pulse-update-") ||
                !File.Exists(Path.Combine(root,"Pulse.exe"))) return 2;
            string path = Path.Combine(stage,args[0]);
            string fresh = Path.Combine(stage,"new");
            using(var parent=Process.GetProcessById(int.Parse(args[1]))) {
                using(var pkg=File.Open(path,FileMode.Open,FileAccess.Read,FileShare.Read)) {
                    Verify(pkg);
                    var info=new ProcessStartInfo(path,"--extract \""+fresh+"\"") {
                        UseShellExecute=false, WorkingDirectory=stage, CreateNoWindow=true
                    };
                    using(var setup=Process.Start(info)) {
                        if (!setup.WaitForExit(180000) || setup.ExitCode!=0)
                            throw new IOException("Could not unpack the update. Check disk space.");
                    }
                }
                foreach(string file in new[]{"Pulse.exe","Review.html","_internal/PulseUpdate.exe",
                                             "_internal/ui/host/Window.exe","_internal/ui/host/dist/index.html"})
                    if(!File.Exists(Path.Combine(fresh,file))) throw new IOException("Incomplete update package.");
                File.Delete(path);
                File.WriteAllText(Path.Combine(stage,"ready"),"OK");
                ready=true;
                if(!parent.WaitForExit(120000)) throw new IOException("Pulse is still running. Close Pulse and try again.");
            }
            Replace(fresh);
            return 0;
        } catch(Exception e) {
            if(args.Length>0 && args[0]=="--verify")return 1;
            if(ready)MessageBox.Show(e.Message+"\nCheck the application folder before trying again.","Pulse update failed");
            else File.WriteAllText(Path.Combine(stage,"error.txt"),e.Message);
            return 1;
        }
    }
}
