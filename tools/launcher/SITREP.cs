// SITREP.exe: the program's own icon on the thing a person double-clicks.
//
// A .cmd file cannot carry an icon - Explorer draws every batch file the
// same - and SITREP.exe is what somebody who got a Windows program from an
// installer expects to find. This is the whole of it: start sitrep.cmd from
// the folder this file is in, with whatever was on the command line, the
// console minimized the way the Start Menu shortcut runs it, so an error
// still has a window to be read in. Nothing is decided here; sitrep.cmd
// decides which Python and sitrep.py decides everything else.
//
// install.ps1 builds it with the C# compiler every Windows has (part of
// the .NET Framework, under C:\Windows\Microsoft.NET), the icon from
// sitrep\static\icons\sitrep.ico - so the source is in the repository and the
// built file is not.
using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

static class Launcher
{
    static int Main(string[] args)
    {
        string here = AppDomain.CurrentDomain.BaseDirectory;
        string cmd = Path.Combine(here, "sitrep.cmd");
        if (!File.Exists(cmd))
        {
            MessageBox.Show("sitrep.cmd is not beside SITREP.exe - this copy is incomplete, or SITREP.exe was moved out of its folder.",
                            "SITREP", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return 2;
        }
        var start = new ProcessStartInfo
        {
            FileName = cmd,
            Arguments = string.Join(" ", Array.ConvertAll(args, a => a.IndexOf(' ') >= 0 ? "\"" + a + "\"" : a)),
            WorkingDirectory = here,
            UseShellExecute = true,
            WindowStyle = ProcessWindowStyle.Minimized,
        };
        try
        {
            Process.Start(start);
        }
        catch (Exception e)
        {
            MessageBox.Show("SITREP could not start: " + e.Message, "SITREP", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        return 0;
    }
}
