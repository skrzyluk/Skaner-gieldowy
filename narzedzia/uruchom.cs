// „Skaner giełdowy.exe”: uruchamia app.py z .venv bez okna konsoli (D103). Budowanie: narzedzia/zbuduj_exe.py
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Windows.Forms;

[assembly: AssemblyTitle("Skaner giełdowy")]
[assembly: AssemblyProduct("Skaner giełdowy")]

static class Uruchom
{
    [STAThread]
    static int Main(string[] argumenty)
    {
        string folder = AppDomain.CurrentDomain.BaseDirectory;
        string python = Path.Combine(folder, @".venv\Scripts\python.exe");
        if (!File.Exists(python) || !File.Exists(Path.Combine(folder, "app.py")))
            return Blad("Obok tego pliku nie ma aplikacji albo środowiska .venv.\nPlik musi leżeć w folderze Skanera; instalacja: README.md. Na pulpicie umieść skrót, nie kopię.");

        var start = new ProcessStartInfo(python, "app.py " + string.Join(" ", argumenty.Select(a => "\"" + a + "\"")))
        {
            WorkingDirectory = folder,
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardOutput = true,  // bez konsoli Python potrzebuje prawdziwych strumieni (uvicorn pyta o sys.stdout)
            RedirectStandardError = true,
            StandardErrorEncoding = Encoding.UTF8,
        };
        start.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";

        var bledy = new Queue<string>();  // ostatnie wiersze, do komunikatu
        using (var proces = new Process { StartInfo = start })
        {
            proces.OutputDataReceived += (s, e) => { };
            proces.ErrorDataReceived += (s, e) =>
            {
                if (string.IsNullOrWhiteSpace(e.Data)) return;
                bledy.Enqueue(e.Data);
                if (bledy.Count > 12) bledy.Dequeue();
            };
            try { proces.Start(); }
            catch (System.ComponentModel.Win32Exception e) { return Blad(e.Message); }
            proces.BeginOutputReadLine();
            proces.BeginErrorReadLine();
            proces.WaitForExit();
            return proces.ExitCode == 0 ? 0 : Blad("Aplikacja zakończyła się błędem (kod " + proces.ExitCode + ").\n\n" + string.Join("\n", bledy));
        }
    }

    static int Blad(string tresc)
    {
        MessageBox.Show(tresc, "Skaner giełdowy", MessageBoxButtons.OK, MessageBoxIcon.Error);
        return 1;
    }
}
