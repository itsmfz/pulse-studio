using System;
using System.Windows.Forms;
using System.Drawing;
using System.Reflection;
using System.IO;
using System.IO.Compression;
using System.Diagnostics;
using System.ComponentModel;

class PulseSetup : Form {
    readonly TextBox location = new TextBox();
    readonly Button install = new Button(), browse = new Button();
    readonly CheckBox link = new CheckBox(), launch = new CheckBox();
    readonly ProgressBar progress = new ProgressBar();
    readonly Label info = new Label();
    bool running;
    const string TitleText="Pulse Studio 2.1 Beta";
    readonly Color acid=Color.FromArgb(193,250,99);
    void Add(Control c,string text,int x,int y,int w,int h) {
        c.Text=text; c.SetBounds(x,y,w,h);Controls.Add(c);
    }
    PulseSetup(){
        Text="Install "+TitleText;
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        Font=new Font("Segoe UI",10);
        AutoScaleMode=AutoScaleMode.Dpi;
        ClientSize=new Size(568,353);
        FormBorderStyle=FormBorderStyle.FixedDialog;StartPosition=FormStartPosition.CenterScreen;
        BackColor=Color.FromArgb(21,24,29);ForeColor=Color.WhiteSmoke;
        MaximizeBox=false;
        var title=new Label(){Font=new Font("Segoe UI",22,FontStyle.Bold),ForeColor=acid};
        Add(title,"PULSE   /   Cue Studio",25,20,500,53);
        Add(new Label(),"Windows  /  Version 2.1 Beta     /     Local MP3 analysis with FFmpeg",28,78,518,25);
        Add(new Label(),"Install in a new folder",28,119,480,22);
        Add(location,Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","Pulse Studio 2.1 Beta"),30,146,409,27);
        Add(browse,"Browse",447,144,88,30); browse.FlatStyle=FlatStyle.Flat;
        browse.Click+=(a,b)=>{using(var d=new FolderBrowserDialog()){d.Description="Select a parent folder for Pulse Studio 2.1 Beta";if(d.ShowDialog()==DialogResult.OK)location.Text=Path.Combine(d.SelectedPath,TitleText);}};
        Add(link,"Create a desktop shortcut",30,190,475,26);link.Checked=true;
        Add(launch,"Open Pulse after installation",30,220,475,26);launch.Checked=true;
        Add(progress,"",30,259,505,5);
        Add(info,"No administrator access required.",28,287,340,48);
        Add(install,"Install Pulse",384,282,151,42);
        install.ForeColor=Color.Black;install.BackColor=acid;install.FlatStyle=FlatStyle.Flat;
        install.Click+=(a,b)=>BeginInstall();
        FormClosing+=(a,e)=>{if(running)e.Cancel=true;};
    }
    static string Extract(string root, Action<int> percent) {
        root=Path.GetFullPath(root);
        if(Directory.Exists(root)||File.Exists(root))throw new IOException("That folder already exists. Choose a new location.");
        using(var src=Assembly.GetExecutingAssembly().GetManifestResourceStream("PulsePayload"))
        using(var zip=new ZipArchive(src,ZipArchiveMode.Read)) {
            int i=0;
            foreach(var file in zip.Entries) {
                string path=Path.GetFullPath(Path.Combine(root,file.FullName));
                if(!path.StartsWith(root+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))throw new InvalidDataException();
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                using(var input=file.Open())
                using(var output=new FileStream(path,FileMode.CreateNew,FileAccess.Write)){input.CopyTo(output);}
                if(++i%5==0)percent(100*i/zip.Entries.Count);
            }
        }
        var exe=Path.Combine(root,"Pulse.exe");
        if(!File.Exists(exe))throw new IOException("Pulse.exe was not extracted.");
        return exe;
    }
    static void Shortcut(string exe) {
        var path=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),"Pulse Studio.lnk");
        if(File.Exists(path))return;
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic shortcut=shell.CreateShortcut(path);
        shortcut.TargetPath=exe;shortcut.WorkingDirectory=Path.GetDirectoryName(exe);shortcut.Save();
    }
    void BeginInstall() {
        string folder=location.Text.Trim();
        if(folder.Length<4 || !Path.IsPathRooted(folder)){info.Text="Choose an absolute folder path.";return;}
        running=true;location.Enabled=browse.Enabled=install.Enabled=link.Enabled=launch.Enabled=false;
        info.Text="Installing application files…";
        var job=new BackgroundWorker(){WorkerReportsProgress=true};
        job.DoWork+=(s,e)=>{e.Result=Extract(folder,n=>job.ReportProgress(n));};
        job.ProgressChanged+=(s,e)=>progress.Value=e.ProgressPercentage;
        job.RunWorkerCompleted+=(s,e)=>{
            running=false;
            if(e.Error!=null){
                MessageBox.Show(e.Error.Message,Text);
                location.Enabled=browse.Enabled=install.Enabled=link.Enabled=launch.Enabled=true;
                info.Text="Choose another folder and try again.";return;
            }
            progress.Value=100;
            string exe=(string)e.Result;
            try{if(link.Checked)Shortcut(exe);}catch(Exception ex){MessageBox.Show("Installed. Shortcut unavailable. "+ex.Message,Text);}
            try{if(launch.Checked)Process.Start(exe);}catch(Exception ex){MessageBox.Show("Installed. Open "+exe+"\n"+ex.Message,Text);}
            Close();
        };
        job.RunWorkerAsync();
    }
    [STAThread] static int Main(string[] args) {
        if(args.Length==2 && args[0]=="--extract") {
            try {Extract(args[1],n=>{});return 0;}catch{return 1;}
        }
        Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new PulseSetup());return 0;
    }
}
