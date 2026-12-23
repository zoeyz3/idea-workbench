using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Reflection;

[assembly: AssemblyVersion("0.4.0.0")]
[assembly: AssemblyProduct("Idea Workbench")]
[assembly: AssemblyTitle("灵感工作台")]

internal static class Runtime {
    public static readonly string Root = AppDomain.CurrentDomain.BaseDirectory;
    public static readonly Encoding Utf8 = new UTF8Encoding(false);

    // Quote for CommandLineToArgvW / CPython, without an intervening command shell.
    private static string Quote(string arg) {
        return "\"" + Regex.Replace(arg, "(\\\\*)(\"|$)", m => {
            var slashes = m.Groups[1].Value;
            return slashes + slashes + (m.Groups[2].Length == 0 ? "" : "\\\"");
        }) + "\"";
    }

    public static Process Start(string[] args, bool pipe) {
        var options = new ProcessStartInfo {
            FileName = Path.Combine(Root, "runtime", "python.exe"),
            Arguments = "-I -B -X utf8 -m desktop.engine " + string.Join(" ", args.Select(Quote)),
            UseShellExecute = false,
            CreateNoWindow = pipe,
            RedirectStandardInput = pipe,
            RedirectStandardOutput = pipe,
            RedirectStandardError = pipe
        };
        if (pipe) {
            options.WorkingDirectory = Root;
            options.StandardOutputEncoding = Utf8;
            options.StandardErrorEncoding = Utf8;
        }
        return Process.Start(options);
    }
}
