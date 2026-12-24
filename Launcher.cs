// Windows 自带 .NET Framework 启动入口，用户无需进入运行库目录。
using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;
using System.Reflection;

[assembly: AssemblyTitle("A7R5 Toolbox")]
[assembly: AssemblyProduct("A7R5 Toolbox")]
[assembly: AssemblyVersion("0.9.14.0")]

internal static class Launcher
{
    // The main app and its embedded resources may be missing at this point.
    private static string Language(string folder, string system)
    {
        try
        {
            string file = Path.Combine(folder, "A7RVToolbox", "ui-language.txt");
            if (File.Exists(file))
            {
                string tag = File.ReadAllText(file).Trim();
                if (tag == "en" || tag == "zh-Hans" || tag == "zh-Hant") return tag;
            }
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
        string[] parts = system.Replace('_', '-').ToLowerInvariant().Split('-');
        if (parts[0] != "zh") return "en";
        if (Array.IndexOf(parts, "hans") >= 0) return "zh-Hans";
        foreach (string part in parts)
            if (part == "hant" || part == "hk" || part == "tw" || part == "mo" || part == "cht") return "zh-Hant";
        return "zh-Hans";
    }

    private static void ShowFailure(string detail)
    {
        string lang = Language(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            System.Globalization.CultureInfo.CurrentUICulture.Name);
        string title = lang == "zh-Hans" ? "A7R5 Toolbox 未能启动" :
            lang == "zh-Hant" ? "A7R5 Toolbox 無法啟動" : "A7R5 Toolbox could not start";
        string missing = lang == "zh-Hans" ? "app 文件夹缺失或不完整。请完整解压 ZIP 后再启动。" :
            lang == "zh-Hant" ? "找不到完整的 app 資料夾。請先完整解壓縮 ZIP 再啟動。" :
            "The app folder is missing or incomplete. Extract the entire ZIP and try again.";
        MessageBox.Show(detail ?? missing, title, MessageBoxButtons.OK, MessageBoxIcon.Error);
    }

    [STAThread]
    private static void Main()
    {
        try
        {
            string app = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "app");
            string exe = Path.Combine(app, "A7R5Toolbox.exe");
            if (!File.Exists(exe) || !File.Exists(Path.Combine(app,"R5Core","R5Core.exe")))
            {
                ShowFailure(null);
                return;
            }
            Process.Start(new ProcessStartInfo(exe) { WorkingDirectory = app, UseShellExecute = false });
        }
        catch (Exception ex)
        {
            ShowFailure(ex.Message);
        }
    }
}
