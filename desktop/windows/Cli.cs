using System;

internal static class Cli {
    static int Main(string[] args) {
        try {
            using (var child = Runtime.Start(args, false)) {
                child.WaitForExit();
                return child.ExitCode;
            }
        } catch (Exception) {
            Console.Error.WriteLine("无法启动本地引擎，请完整解压 Windows 版后重试。");
            return 1;
        }
    }
}
