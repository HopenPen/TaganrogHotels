using System;
using System.Diagnostics;
using System.IO;
using System.Threading.Tasks;

class CmdNoAutoRun
{
    static int Main()
    {
        string raw = Environment.CommandLine;
        int end = raw.StartsWith("\"") ? raw.IndexOf('"', 1) + 1
                                         : raw.IndexOf(' ');
        string tail = end < 0 ? "" : raw.Substring(end);
        var start = new ProcessStartInfo(
            Path.Combine(Environment.SystemDirectory, "cmd.exe"), "/d " + tail);
        start.UseShellExecute = false;
        start.CreateNoWindow = true;
        start.RedirectStandardOutput = true;
        start.RedirectStandardError = true;
        start.RedirectStandardInput = true;
        using (var process = Process.Start(start))
        {
            var output = Task.Factory.StartNew(() =>
                process.StandardOutput.BaseStream.CopyTo(Console.OpenStandardOutput()));
            var error = Task.Factory.StartNew(() =>
                process.StandardError.BaseStream.CopyTo(Console.OpenStandardError()));
            Task.Factory.StartNew(() => {
                try {
                    Console.OpenStandardInput().CopyTo(process.StandardInput.BaseStream);
                    process.StandardInput.Close();
                } catch (IOException) { }
            });
            process.WaitForExit();
            Task.WaitAll(output, error);
            return process.ExitCode;
        }
    }
}
