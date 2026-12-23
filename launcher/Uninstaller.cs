using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace GanitFlowUninstaller
{
    internal sealed class UninstallForm : Form
    {
        private const string FeedbackUrl = "https://ganitflow.vercel.app/api/uninstall-feedback";

        private readonly ComboBox _cmbReason;
        private readonly TextBox _txtNote;
        private readonly Label _lblFeedback;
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
            ClientSize = new Size(470, 325);
            BackColor = Color.FromArgb(14, 16, 22);
            ForeColor = Color.FromArgb(244, 244, 246);
            Font = new Font("Segoe UI", 9.5f);

            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }

            var title = new Label
            {
                Text = "Uninstall ganitFlow Desktop Studio",
                Font = new Font("Segoe UI", 13f, FontStyle.Bold),
                Location = new Point(22, 16),
                Size = new Size(426, 28)
            };

            var desc = new Label
            {
                Text = "Removes the ganitFlow runtime, Python environment, and shortcuts from:\n" + _installDir,
                ForeColor = Color.FromArgb(161, 168, 184),
                Location = new Point(22, 48),
                Size = new Size(426, 42)
            };

            _lblFeedback = new Label
            {
                Text = "Quick feedback (optional — helps improve ganitFlow):",
                ForeColor = Color.FromArgb(203, 213, 225),
                Location = new Point(22, 98),
                Size = new Size(426, 20)
            };

            _cmbReason = new ComboBox
            {
                Location = new Point(22, 122),
                Size = new Size(426, 26),
                DropDownStyle = ComboBoxStyle.DropDownList,
                BackColor = Color.FromArgb(24, 28, 38),
                ForeColor = Color.FromArgb(244, 244, 246)
            };
            _cmbReason.Items.AddRange(new object[]
            {
                "Select a reason (optional)...",
                "Setup or dependencies took too long",
                "Too much disk space / Ollama too heavy",
                "Video or math output didn't match needs",
                "Just testing or reinstalling",
                "Other"
            });
            _cmbReason.SelectedIndex = 0;

            _txtNote = new TextBox
            {
                Location = new Point(22, 154),
                Size = new Size(426, 26),
                BackColor = Color.FromArgb(24, 28, 38),
                ForeColor = Color.FromArgb(244, 244, 246),
                BorderStyle = BorderStyle.FixedSingle,
                MaxLength = 400
            };

            _chkWipeUserData = new CheckBox
            {
                Text = "Also delete saved lessons and API keys (.env, lessons/)",
                Location = new Point(24, 190),
                Size = new Size(424, 24),
                Checked = false,
                ForeColor = Color.FromArgb(248, 113, 113)
            };

            _progress = new ProgressBar
            {
                Location = new Point(22, 148),
                Size = new Size(426, 20),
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
                Location = new Point(22, 226),
                Size = new Size(426, 22)
            };

            _btnUninstall = new Button
            {
                Text = "Uninstall",
                Location = new Point(246, 268),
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
                Location = new Point(356, 268),
                Size = new Size(92, 34),
                FlatStyle = FlatStyle.Flat,
                BackColor = Color.FromArgb(30, 34, 46),
                ForeColor = Color.FromArgb(226, 232, 240)
            };
            _btnCancel.FlatAppearance.BorderSize = 0;
            _btnCancel.Click += (s, e) => Close();

            Controls.Add(title);
            Controls.Add(desc);
            Controls.Add(_lblFeedback);
            Controls.Add(_cmbReason);
            Controls.Add(_txtNote);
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

        private static string EscapeJson(string s)
        {
            if (string.IsNullOrEmpty(s)) return "";
            return s.Replace("\\", "\\\\").Replace("\"", "\\\"").Replace("\r", " ").Replace("\n", " ");
        }

        private void SendUninstallNotification(string reason, string note, bool wipeAll, string edition)
        {
            try
            {
                ServicePointManager.SecurityProtocol = (SecurityProtocolType)12288 | (SecurityProtocolType)3072;
                var req = (HttpWebRequest)WebRequest.Create(FeedbackUrl);
                req.Method = "POST";
                req.ContentType = "application/json";
                req.Timeout = 3500;
                req.ReadWriteTimeout = 3500;
                string json = string.Format(
                    "{{\"reason\":\"{0}\",\"note\":\"{1}\",\"wipedUserData\":{2},\"edition\":\"{3}\",\"os\":\"{4}\"}}",
                    EscapeJson(reason),
                    EscapeJson(note),
                    wipeAll ? "true" : "false",
                    EscapeJson(edition),
                    EscapeJson(Environment.OSVersion.VersionString)
                );
                byte[] data = Encoding.UTF8.GetBytes(json);
                req.ContentLength = data.Length;
                using (var s = req.GetRequestStream()) s.Write(data, 0, data.Length);
                using (var resp = (HttpWebResponse)req.GetResponse()) { }
            }
            catch { }
        }

        private void RunUninstall()
        {
            bool wipeAll = _chkWipeUserData.Checked;
            string reason = _cmbReason.SelectedIndex > 0 ? _cmbReason.SelectedItem.ToString() : "No reason selected";
            string note = _txtNote.Text.Trim();
            string edition = "unknown";
            try
            {
                string profFile = Path.Combine(_installDir, ".ganitflow_profile");
                if (File.Exists(profFile)) edition = File.ReadAllText(profFile).Trim();
            }
            catch { }

            _btnUninstall.Enabled = false;
            _btnCancel.Enabled = false;
            _lblFeedback.Visible = false;
            _cmbReason.Visible = false;
            _txtNote.Visible = false;
            _chkWipeUserData.Visible = false;

            _progress.Value = 5;
            _progress.Visible = true;
            _status.Text = "Sending feedback & stopping ganitFlow...";

            Task.Run(() =>
            {
                SetProgress(10, "Submitting uninstall notification...");
                SendUninstallNotification(reason, note, wipeAll, edition);

                SetProgress(20, "Stopping running ganitFlow processes...");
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
                        int pct = 25 + (int)(55.0 * (i + 1) / totalSteps);
                        SetProgress(pct, "Removing " + dName + "...");
                        TryDeleteDirectory(dirs[i]);
                    }

                    SetProgress(84, "Cleaning remaining runtime files...");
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

                SetProgress(100, wipeAll
                    ? "Done! ganitFlow and all user data have been removed."
                    : "Done! Runtime removed (saved lessons & .env preserved).");
                BeginInvoke((Action)(() =>
                {
                    _status.ForeColor = Color.FromArgb(52, 211, 153);
                    _btnUninstall.Visible = false;
                    _btnCancel.Text = "Close";
                    _btnCancel.BackColor = Color.FromArgb(56, 189, 248);
                    _btnCancel.ForeColor = Color.FromArgb(9, 10, 15);
                    _btnCancel.Font = new Font("Segoe UI", 9.5f, FontStyle.Bold);
                    _btnCancel.Enabled = true;
                    AcceptButton = _btnCancel;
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
