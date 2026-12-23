using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace GanitFlowUninstaller
{
    internal sealed class UninstallForm : Form
    {
        private readonly CheckBox _chkWipeUserData;
        private readonly ProgressBar _progress;
        private readonly Button _btnUninstall;
        private readonly Button _btnCancel;
        private readonly Label _status;
        private readonly string _installDir;

        public UninstallForm()
        {
            _installDir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "ganitFlow"
            );

            Text = "ganitFlow Uninstaller";
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            MinimizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(460, 235);
            BackColor = Color.FromArgb(14, 16, 22);
            ForeColor = Color.FromArgb(244, 244, 246);
            Font = new Font("Segoe UI", 9.5f);

            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }

            var title = new Label
            {
                Text = "Uninstall ganitFlow Desktop Studio",
                Font = new Font("Segoe UI", 13f, FontStyle.Bold),
                Location = new Point(22, 18),
                Size = new Size(416, 28)
            };

            var desc = new Label
            {
                Text = "Removes the ganitFlow runtime, Python environment, and desktop shortcuts from:\n" + _installDir,
                ForeColor = Color.FromArgb(161, 168, 184),
                Location = new Point(22, 52),
                Size = new Size(416, 48)
            };

            _chkWipeUserData = new CheckBox
            {
                Text = "Also delete saved lessons and API keys (.env, lessons/)",
                Location = new Point(24, 108),
                Size = new Size(414, 24),
                Checked = false,
                ForeColor = Color.FromArgb(248, 113, 113)
            };

            _progress = new ProgressBar
            {
                Location = new Point(22, 110),
                Size = new Size(416, 18),
                Minimum = 0,
                Maximum = 100,
                Value = 0,
                Style = ProgressBarStyle.Continuous,
                Visible = false
            };

            _status = new Label
            {
                Text = Directory.Exists(_installDir) ? "Ready to uninstall." : "No AppData installation found (will still clean shortcuts).",
                ForeColor = Color.FromArgb(56, 189, 248),
                Location = new Point(22, 142),
                Size = new Size(416, 22)
            };

            _btnUninstall = new Button
            {
                Text = "Uninstall",
                Location = new Point(236, 180),
                Size = new Size(100, 34),
                FlatStyle = FlatStyle.Flat,
                BackColor = Color.FromArgb(220, 38, 38),
                ForeColor = Color.White,
                Font = new Font("Segoe UI", 9.5f, FontStyle.Bold)
            };
            _btnUninstall.FlatAppearance.BorderSize = 0;
            _btnUninstall.Click += (s, e) => RunUninstall();

            _btnCancel = new Button
            {
                Text = "Cancel",
                Location = new Point(346, 180),
                Size = new Size(92, 34),
                FlatStyle = FlatStyle.Flat,
                BackColor = Color.FromArgb(30, 34, 46),
                ForeColor = Color.FromArgb(226, 232, 240)
            };
            _btnCancel.FlatAppearance.BorderSize = 0;
            _btnCancel.Click += (s, e) => Close();

            Controls.Add(title);
            Controls.Add(desc);
            Controls.Add(_chkWipeUserData);
            Controls.Add(_progress);
            Controls.Add(_status);
            Controls.Add(_btnUninstall);
            Controls.Add(_btnCancel);
        }

        private void SetProgress(int pct, string text)
        {
            if (IsDisposed) return;
            Action act = () =>
            {
                _progress.Value = Math.Max(0, Math.Min(100, pct));
                _status.Text = text;
            };
            if (InvokeRequired) BeginInvoke(act);
            else act();
        }

        private void RunUninstall()
        {
            bool wipeAll = _chkWipeUserData.Checked;
            _btnUninstall.Enabled = false;
            _btnCancel.Enabled = false;
            _chkWipeUserData.Visible = false;
            _progress.Value = 5;
            _progress.Visible = true;
            _status.Text = "Stopping running ganitFlow processes...";

            Task.Run(() =>
            {
                SetProgress(15, "Stopping running ganitFlow processes...");
                StopGanitFlowProcesses();

                if (Directory.Exists(_installDir))
                {
                    var dirs = new List<string>();
                    foreach (string dir in Directory.GetDirectories(_installDir))
                    {
                        string name = Path.GetFileName(dir);
                        if (!wipeAll && string.Equals(name, "lessons", StringComparison.OrdinalIgnoreCase)) continue;
                        dirs.Add(dir);
                    }

                    int totalSteps = Math.Max(1, dirs.Count + 1);
                    for (int i = 0; i < dirs.Count; i++)
                    {
                        string dName = Path.GetFileName(dirs[i]);
                        int pct = 20 + (int)(60.0 * (i + 1) / totalSteps);
                        SetProgress(pct, "Removing " + dName + "...");
                        TryDeleteDirectory(dirs[i]);
                    }

                    SetProgress(82, "Cleaning remaining runtime files...");
                    foreach (string file in Directory.GetFiles(_installDir))
                    {
                        string name = Path.GetFileName(file);
                        if (!wipeAll && string.Equals(name, ".env", StringComparison.OrdinalIgnoreCase)) continue;
                        try { File.Delete(file); } catch { }
                    }

                    if (wipeAll) TryDeleteDirectory(_installDir);
                }

                SetProgress(92, "Cleaning desktop & Start Menu shortcuts...");
                RemoveShortcuts();

                string selfPath = Path.GetFullPath(Application.ExecutablePath);
                if (selfPath.StartsWith(_installDir, StringComparison.OrdinalIgnoreCase))
                {
                    try
                    {
                        Process.Start(new ProcessStartInfo
                        {
                            FileName = "cmd.exe",
                            Arguments = string.Format("/c ping 127.0.0.1 -n 2 > nul & del /f /q \"{0}\"", selfPath),
                            CreateNoWindow = true,
                            UseShellExecute = false
                        });
                    }
                    catch { }
                }

                SetProgress(100, "Uninstall complete.");
                BeginInvoke((Action)(() =>
                {
                    MessageBox.Show(
                        wipeAll
                            ? "ganitFlow and all user data have been completely removed."
                            : "ganitFlow runtime has been removed. Saved lessons and .env were preserved.",
                        "ganitFlow Uninstaller",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Information
                    );
                    Close();
                }));
            });
        }

        private void StopGanitFlowProcesses()
        {
            int myPid = Process.GetCurrentProcess().Id;
            foreach (string procName in new[] { "ganitFlow", "pythonw", "python" })
            {
                try
                {
                    foreach (Process p in Process.GetProcessesByName(procName))
                    {
                        if (p.Id == myPid) continue;
                        try
                        {
                            string path = p.MainModule != null ? p.MainModule.FileName : "";
                            if (procName == "ganitFlow" || path.IndexOf("ganitFlow", StringComparison.OrdinalIgnoreCase) >= 0)
                            {
                                p.Kill();
                                p.WaitForExit(3000);
                            }
                        }
                        catch { }
                    }
                }
                catch { }
            }
            Thread.Sleep(300);
        }

        private static void TryDeleteDirectory(string target)
        {
            for (int i = 0; i < 3; i++)
            {
                try
                {
                    if (Directory.Exists(target)) Directory.Delete(target, true);
                    return;
                }
                catch { Thread.Sleep(350); }
            }
        }

        private static void RemoveShortcuts()
        {
            string[] candidates =
            {
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), "ganitFlow.lnk"),
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), "Apps", "Custom", "ganitFlow.lnk"),
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.StartMenu), "Programs", "ganitFlow.lnk"),
            };
            foreach (string c in candidates)
            {
                try { if (File.Exists(c)) File.Delete(c); } catch { }
            }
        }
    }

    internal static class Program
    {
        [STAThread]
        private static void Main()
        {
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new UninstallForm());
        }
    }
}
