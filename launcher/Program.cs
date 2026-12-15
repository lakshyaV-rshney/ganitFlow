using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace GanitFlowLauncher
{
    internal static class NativeWin32
    {
        public const int SW_RESTORE = 9;

        [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        public static extern IntPtr FindWindow(string lpClassName, string lpWindowName);

        [DllImport("user32.dll")]
        public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);

        [DllImport("user32.dll")]
        public static extern bool SetForegroundWindow(IntPtr hWnd);
    }

    internal static class Program
    {
        internal const string RepoApiSha = "https://api.github.com/repos/lakshyaV-rshney/ganitFlow/commits/main";
        internal const string RepoZipUrl = "https://github.com/lakshyaV-rshney/ganitFlow/archive/refs/heads/main.zip";
        internal const string DesktopWindowTitle = "ganitFlow \u2014 Local AI STEM Visual Explainer";
        internal const string SplashWindowTitle = "ganitFlow Startup";
        private const string MutexName = "Local\\ganitFlow_SingleInstance_v2";

        [STAThread]
        private static void Main()
        {
            ConfigureTls();
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            bool createdNew = false;
            Mutex mutex = null;
            try
            {
                mutex = new Mutex(true, MutexName, out createdNew);
            }
            catch (AbandonedMutexException)
            {
                createdNew = true;
            }

            try
            {
                if (!createdNew)
                {
                    // Already running: silently bring either desktop window or splash screen to front
                    IntPtr hwnd = NativeWin32.FindWindow(null, DesktopWindowTitle);
                    if (hwnd == IntPtr.Zero) hwnd = NativeWin32.FindWindow(null, SplashWindowTitle);
                    if (hwnd != IntPtr.Zero)
                    {
                        NativeWin32.ShowWindow(hwnd, NativeWin32.SW_RESTORE);
                        NativeWin32.SetForegroundWindow(hwnd);
                    }
                    return;
                }

                var context = new GanitFlowContext();
                Application.Run(context);
            }
            finally
            {
                if (mutex != null)
                {
                    if (createdNew)
                    {
                        try { mutex.ReleaseMutex(); } catch { }
                    }
                    try { mutex.Dispose(); } catch { }
                }
            }
        }

        private static void ConfigureTls()
        {
            try
            {
                ServicePointManager.SecurityProtocol = (SecurityProtocolType)12288 | (SecurityProtocolType)3072;
            }
            catch
            {
                try { ServicePointManager.SecurityProtocol = (SecurityProtocolType)3072; } catch { }
            }
        }
    }

    internal sealed class SplashForm : Form
    {
        private readonly Label _statusLabel;
        private readonly ProgressBar _progress;
        private readonly Label _updateLabel;
        private readonly Button _btnUpdate;
        private readonly Button _btnSkip;
        private readonly ManualResetEventSlim _promptSignal = new ManualResetEventSlim(false);
        private bool _promptResult;

        public SplashForm(Icon appIcon)
        {
            Text = Program.SplashWindowTitle;
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.CenterScreen;
            ShowInTaskbar = true;
            TopMost = true;
            Size = new Size(460, 168);
            BackColor = Color.FromArgb(10, 10, 12);
            DoubleBuffered = true;

            if (appIcon != null) Icon = appIcon;

            var picture = new PictureBox
            {
                Size = new Size(50, 50),
                Location = new Point(26, 26),
                SizeMode = PictureBoxSizeMode.StretchImage,
                BackColor = Color.Transparent
            };
            if (appIcon != null)
            {
                try { picture.Image = new Icon(appIcon, 48, 48).ToBitmap(); }
                catch { picture.Image = appIcon.ToBitmap(); }
            }

            var title = new Label
            {
                Text = "ganitFlow",
                ForeColor = Color.FromArgb(244, 244, 246),
                Font = new Font("Segoe UI", 17f, FontStyle.Bold),
                AutoSize = true,
                Location = new Point(90, 23),
                BackColor = Color.Transparent
            };

            var subtitle = new Label
            {
                Text = "Textbook-Grounded Visual STEM Studio",
                ForeColor = Color.FromArgb(148, 163, 184),
                Font = new Font("Segoe UI", 9.5f, FontStyle.Regular),
                AutoSize = true,
                Location = new Point(92, 55),
                BackColor = Color.Transparent
            };

            _statusLabel = new Label
            {
                Text = "Checking for updates...",
                ForeColor = Color.FromArgb(56, 189, 248),
                Font = new Font("Segoe UI", 9.5f, FontStyle.Regular),
                Size = new Size(408, 22),
                Location = new Point(26, 98),
                BackColor = Color.Transparent
            };

            _progress = new ProgressBar
            {
                Style = ProgressBarStyle.Marquee,
                MarqueeAnimationSpeed = 22,
                Size = new Size(408, 6),
                Location = new Point(26, 128)
            };

            _updateLabel = new Label
            {
                Text = "",
                ForeColor = Color.FromArgb(226, 232, 240),
                Font = new Font("Segoe UI", 9f, FontStyle.Regular),
                Size = new Size(408, 22),
                Location = new Point(26, 142),
                BackColor = Color.Transparent,
                Visible = false
            };

            _btnUpdate = new Button
            {
                Text = "Update Now",
                Size = new Size(124, 32),
                Location = new Point(26, 170),
                FlatStyle = FlatStyle.Flat,
                BackColor = Color.FromArgb(2, 132, 199),
                ForeColor = Color.White,
                Font = new Font("Segoe UI", 9.5f, FontStyle.Bold),
                Cursor = Cursors.Hand,
                Visible = false
            };
            _btnUpdate.FlatAppearance.BorderSize = 0;
            _btnUpdate.Click += (s, e) => ResolvePrompt(true);

            _btnSkip = new Button
            {
                Text = "Skip",
                Size = new Size(94, 32),
                Location = new Point(160, 170),
                FlatStyle = FlatStyle.Flat,
                BackColor = Color.FromArgb(30, 41, 59),
                ForeColor = Color.FromArgb(226, 232, 240),
                Font = new Font("Segoe UI", 9.5f, FontStyle.Regular),
                Cursor = Cursors.Hand,
                Visible = false
            };
            _btnSkip.FlatAppearance.BorderColor = Color.FromArgb(51, 65, 85);
            _btnSkip.FlatAppearance.BorderSize = 1;
            _btnSkip.Click += (s, e) => ResolvePrompt(false);

            Controls.Add(picture);
            Controls.Add(title);
            Controls.Add(subtitle);
            Controls.Add(_statusLabel);
            Controls.Add(_progress);
            Controls.Add(_updateLabel);
            Controls.Add(_btnUpdate);
            Controls.Add(_btnSkip);

            FormClosing += (s, e) => { _promptSignal.Set(); };
        }

        private void ResolvePrompt(bool acceptUpdate)
        {
            _promptResult = acceptUpdate;
            _updateLabel.Visible = false;
            _btnUpdate.Visible = false;
            _btnSkip.Visible = false;
            _progress.Visible = true;
            Size = new Size(460, 168);
            Invalidate();
            _promptSignal.Set();
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            using (var pen = new Pen(Color.FromArgb(35, 39, 52), 1))
            {
                e.Graphics.DrawRectangle(pen, 0, 0, Width - 1, Height - 1);
            }
        }

        public void SetStatus(string text)
        {
            if (IsDisposed) return;
            if (InvokeRequired)
            {
                try { BeginInvoke((Action)(() => SetStatus(text))); } catch { }
                return;
            }
            _statusLabel.Text = text;
        }

        public bool AskUpdateOnSplash(string headline, string detail)
        {
            _promptSignal.Reset();
            _promptResult = false;
            Action showPrompt = () =>
            {
                if (IsDisposed) { _promptSignal.Set(); return; }
                _statusLabel.Text = headline;
                _progress.Visible = false;
                _updateLabel.Text = detail;
                _updateLabel.Visible = true;
                _btnUpdate.Visible = true;
                _btnSkip.Visible = true;
                Size = new Size(460, 222);
                Show();
                NativeWin32.ShowWindow(Handle, NativeWin32.SW_RESTORE);
                NativeWin32.SetForegroundWindow(Handle);
                Invalidate();
            };

            if (InvokeRequired) BeginInvoke(showPrompt);
            else showPrompt();

            _promptSignal.Wait();
            return _promptResult;
        }
    }

    internal sealed class GanitFlowContext : ApplicationContext
    {
        private readonly string _exeDir;
        private readonly string _installDir;
        private readonly string _workDir;
        private readonly Icon _appIcon;
        private readonly NotifyIcon _trayIcon;
        private readonly SplashForm _splash;
        private readonly Control _uiMarshaler;
        private readonly ToolStripMenuItem _versionItem;

        private Process _desktopProc;
        private volatile bool _isShuttingDown;
        private string _currentVersionLabel = "local";

        public GanitFlowContext()
        {
            _exeDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
            _installDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "ganitFlow");
            _workDir = File.Exists(Path.Combine(_exeDir, "app", "main.py")) ? _exeDir : _installDir;

            try { _appIcon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); }
            catch { _appIcon = SystemIcons.Application; }

            _versionItem = new ToolStripMenuItem("Build: checking...") { Enabled = false };
            var menu = new ContextMenuStrip();
            menu.Items.Add(new ToolStripMenuItem("Bring Window to Front", null, (s, e) => FocusDesktopWindow()) { Font = new Font("Segoe UI", 9f, FontStyle.Bold) });
            menu.Items.Add(new ToolStripMenuItem("Check for Updates", null, (s, e) => Task.Run(() => ManualUpdateCheck())));
            menu.Items.Add(new ToolStripMenuItem("Open Project Folder", null, (s, e) => OpenWorkDir()));
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add(_versionItem);
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add(new ToolStripMenuItem("Exit ganitFlow (Stop Server)", null, (s, e) => ShutdownAndExit()));

            _trayIcon = new NotifyIcon
            {
                Icon = _appIcon,
                Text = "ganitFlow — AI Visual STEM Studio",
                ContextMenuStrip = menu,
                Visible = true
            };
            _trayIcon.DoubleClick += (s, e) => FocusDesktopWindow();

            _uiMarshaler = new Control();
            var unusedHandle = _uiMarshaler.Handle;

            _splash = new SplashForm(_appIcon);
            _splash.Show();

            AppDomain.CurrentDomain.ProcessExit += (s, e) => CleanupProcesses();
            Task.Run(() => StartupSequence());
        }

        private void StartupSequence()
        {
            try
            {
                Directory.CreateDirectory(_workDir);

                _splash.SetStatus("Checking GitHub for updates...");
                CheckAndPromptUpdates(isManual: false);
                UpdateVersionMenuText();

                EnsureLocalEnvFile();

                if (NeedsFirstTimeSetup())
                {
                    RunOnUi(() => _splash.Hide());
                    bool setupOk = RunVisibleSetupOnly();
                    if (!setupOk)
                    {
                        RunOnUi(() =>
                        {
                            MessageBox.Show(
                                "ganitFlow first-time setup did not complete.\nPlease check your internet connection and retry.",
                                "ganitFlow Setup",
                                MessageBoxButtons.OK,
                                MessageBoxIcon.Warning
                            );
                        });
                        ShutdownAndExit();
                        return;
                    }
                    RunOnUi(() => _splash.Show());
                }
                else
                {
                    SyncRequirementsIfNeeded(hidden: true);
                }

                _splash.SetStatus("Launching ganitFlow Studio window...");
                if (!StartDesktopShellAndWaitForWindow())
                {
                    RunOnUi(() =>
                    {
                        _splash.Hide();
                        MessageBox.Show(
                            "Could not open the ganitFlow WebView2 desktop window.\nRun Setup_and_Run.bat to check Python environment health.",
                            "ganitFlow Startup Error",
                            MessageBoxButtons.OK,
                            MessageBoxIcon.Error
                        );
                    });
                    ShutdownAndExit();
                }
            }
            catch (Exception ex)
            {
                RunOnUi(() =>
                {
                    _splash.Hide();
                    MessageBox.Show("Startup error:\n" + ex.Message, "ganitFlow", MessageBoxButtons.OK, MessageBoxIcon.Error);
                });
                ShutdownAndExit();
            }
        }

        private void EnsureLocalEnvFile()
        {
            string envPath = Path.Combine(_workDir, ".env");
            string examplePath = Path.Combine(_workDir, ".env.example");
            if (!File.Exists(envPath) && File.Exists(examplePath))
            {
                try { File.Copy(examplePath, envPath, false); } catch { }
            }
        }

        private bool NeedsFirstTimeSetup()
        {
            string pyw = Path.Combine(_workDir, ".venv", "Scripts", "pythonw.exe");
            string desktopPy = Path.Combine(_workDir, "app", "desktop.py");
            if (!File.Exists(pyw) || !File.Exists(desktopPy)) return true;

            string ollama = FindOllamaExe();
            if (string.IsNullOrEmpty(ollama)) return true;

            string listOut = RunHiddenCapture(ollama, "list", _workDir, 4000);
            if (listOut == null || listOut.IndexOf("qwen2.5-coder:3b", StringComparison.OrdinalIgnoreCase) < 0)
            {
                return true;
            }
            return false;
        }

        private bool RunVisibleSetupOnly()
        {
            string bat = Path.Combine(_workDir, "Setup_and_Run.bat");
            if (!File.Exists(bat)) return false;
            var psi = new ProcessStartInfo
            {
                FileName = "cmd.exe",
                Arguments = string.Format("/c \"\"{0}\" --setup-only\"", bat),
                WorkingDirectory = _workDir,
                UseShellExecute = true
            };
            using (var proc = Process.Start(psi))
            {
                if (proc == null) return false;
                proc.WaitForExit();
                return proc.ExitCode == 0;
            }
        }

        private bool CheckAndPromptUpdates(bool isManual)
        {
            string gitDir = Path.Combine(_workDir, ".git");

            // Case 1: Clean git developer checkout
            if (Directory.Exists(gitDir) && File.Exists(Path.Combine(_workDir, "app", "main.py")))
            {
                string headSha = (RunHiddenCapture("git", "rev-parse --short HEAD", _workDir, 2500) ?? "").Trim();
                if (!string.IsNullOrEmpty(headSha)) _currentVersionLabel = headSha;

                string dirty = RunHiddenCapture("git", "status --porcelain", _workDir, 2500);
                if (!string.IsNullOrWhiteSpace(dirty))
                {
                    if (isManual) ShowBalloon("ganitFlow", "Workspace has local uncommitted edits; skipped pull.");
                    return false;
                }

                RunHiddenCapture("git", "fetch origin main --quiet", _workDir, 4500);
                string behindStr = (RunHiddenCapture("git", "rev-list HEAD..origin/main --count", _workDir, 2500) ?? "").Trim();
                int behind = 0;
                int.TryParse(behindStr, out behind);
                if (behind > 0)
                {
                    string remoteShort = (RunHiddenCapture("git", "rev-parse --short origin/main", _workDir, 2500) ?? "origin/main").Trim();
                    bool apply = _splash.AskUpdateOnSplash(
                        "Update Available on GitHub",
                        string.Format("{0} new commit(s) ready ({1} -> {2})", behind, _currentVersionLabel, remoteShort)
                    );
                    if (!apply) return false;

                    _splash.SetStatus(string.Format("Pulling {0} commit(s)...", behind));
                    RunHiddenCapture("git", "pull --ff-only origin main", _workDir, 15000);
                    string newHead = (RunHiddenCapture("git", "rev-parse --short HEAD", _workDir, 2500) ?? "").Trim();
                    if (!string.IsNullOrEmpty(newHead)) _currentVersionLabel = newHead;
                    SyncRequirementsIfNeeded(hidden: true);
                    if (isManual) ShowBalloon("ganitFlow Updated", "Updated cleanly to " + _currentVersionLabel + ".");
                    return true;
                }

                if (isManual) ShowBalloon("ganitFlow", "Up to date (" + _currentVersionLabel + ").");
                return false;
            }

            // Case 2: Standalone install (%LOCALAPPDATA%\ganitFlow)
            string remoteSha = FetchRemoteMainSha();
            string verFile = Path.Combine(_workDir, ".ganitflow_version");
            string localSha = File.Exists(verFile) ? File.ReadAllText(verFile).Trim() : "";
            string localShort = !string.IsNullOrEmpty(localSha) ? localSha.Substring(0, Math.Min(7, localSha.Length)) : "none";
            if (!string.IsNullOrEmpty(localSha)) _currentVersionLabel = localShort;

            bool missingCore = !File.Exists(Path.Combine(_workDir, "app", "main.py")) || !File.Exists(Path.Combine(_workDir, "app", "desktop.py"));
            bool hasNewCommit = !string.IsNullOrEmpty(remoteSha) && !string.Equals(remoteSha, localSha, StringComparison.OrdinalIgnoreCase);

            if (!missingCore && !hasNewCommit)
            {
                if (isManual) ShowBalloon("ganitFlow", "Already on latest build (" + _currentVersionLabel + ").");
                return false;
            }

            string remoteShortSha = !string.IsNullOrEmpty(remoteSha) ? remoteSha.Substring(0, Math.Min(7, remoteSha.Length)) : "main";
            if (!missingCore)
            {
                bool apply = _splash.AskUpdateOnSplash(
                    "Update Available on GitHub",
                    string.Format("New build {0} available (installed: {1})", remoteShortSha, localShort)
                );
                if (!apply) return false;
            }

            _splash.SetStatus(missingCore
                ? "Downloading ganitFlow Studio (" + remoteShortSha + ")..."
                : "Updating ganitFlow to " + remoteShortSha + "...");

            string tmpZip = Path.Combine(Path.GetTempPath(), "ganitFlow_main_" + Guid.NewGuid().ToString("N") + ".zip");
            string tmpExtract = Path.Combine(Path.GetTempPath(), "ganitFlow_ext_" + Guid.NewGuid().ToString("N"));
            try
            {
                using (var wc = new WebClient())
                {
                    wc.Headers.Add("User-Agent", "ganitFlow-Launcher");
                    wc.DownloadFile(Program.RepoZipUrl, tmpZip);
                }
                ZipFile.ExtractToDirectory(tmpZip, tmpExtract);
                string[] topDirs = Directory.GetDirectories(tmpExtract);
                if (topDirs.Length == 0) return false;

                CopyUpdatedTreePreservingUserData(topDirs[0], _workDir);
                if (!string.IsNullOrEmpty(remoteSha))
                {
                    File.WriteAllText(verFile, remoteSha);
                    _currentVersionLabel = remoteShortSha;
                }
                SyncRequirementsIfNeeded(hidden: true);
                if (isManual) ShowBalloon("ganitFlow Updated", "Updated cleanly to " + _currentVersionLabel + ".");
                return true;
            }
            catch (Exception ex)
            {
                if (missingCore) throw new InvalidOperationException("Initial download failed: " + ex.Message, ex);
                if (isManual) ShowBalloon("ganitFlow Update", "Could not download update; keeping current build.");
                return false;
            }
            finally
            {
                try { if (File.Exists(tmpZip)) File.Delete(tmpZip); } catch { }
                try { if (Directory.Exists(tmpExtract)) Directory.Delete(tmpExtract, true); } catch { }
            }
        }

        private static void CopyUpdatedTreePreservingUserData(string srcRoot, string dstRoot)
        {
            string runningExe = Path.GetFullPath(Application.ExecutablePath);
            var preserveRoots = new Regex(@"^(\.env|\.venv|lessons|temp|app_profile|webview_profile|\.ganitflow_version|\.ganitflow_req_hash)([\\/]|$)", RegexOptions.IgnoreCase);

            foreach (string file in Directory.GetFiles(srcRoot, "*", SearchOption.AllDirectories))
            {
                string rel = file.Substring(srcRoot.Length).TrimStart(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
                if (preserveRoots.IsMatch(rel)) continue;

                string destFile = Path.Combine(dstRoot, rel);
                if (string.Equals(Path.GetFullPath(destFile), runningExe, StringComparison.OrdinalIgnoreCase)) continue;

                string parent = Path.GetDirectoryName(destFile);
                if (!string.IsNullOrEmpty(parent) && !Directory.Exists(parent))
                {
                    Directory.CreateDirectory(parent);
                }

                try { File.Copy(file, destFile, true); } catch { }
            }
        }

        private string FetchRemoteMainSha()
        {
            try
            {
                var req = (HttpWebRequest)WebRequest.Create(Program.RepoApiSha);
                req.Method = "GET";
                req.UserAgent = "ganitFlow-Launcher";
                req.Accept = "application/vnd.github.sha";
                req.Timeout = 3000;
                req.ReadWriteTimeout = 3000;
                using (var resp = (HttpWebResponse)req.GetResponse())
                using (var stream = resp.GetResponseStream())
                using (var reader = new StreamReader(stream, Encoding.UTF8))
                {
                    string body = (reader.ReadToEnd() ?? "").Trim();
                    return Regex.IsMatch(body, "^[0-9a-fA-F]{40}$") ? body : "";
                }
            }
            catch
            {
                return "";
            }
        }

        private void SyncRequirementsIfNeeded(bool hidden)
        {
            string reqFile = Path.Combine(_workDir, "requirements.txt");
            string pyExe = Path.Combine(_workDir, ".venv", "Scripts", "python.exe");
            if (!File.Exists(reqFile) || !File.Exists(pyExe)) return;

            string curHash = Sha256File(reqFile);
            string hashFile = Path.Combine(_workDir, ".ganitflow_req_hash");
            string oldHash = File.Exists(hashFile) ? File.ReadAllText(hashFile).Trim() : "";
            string sitePackages = Path.Combine(_workDir, ".venv", "Lib", "site-packages");
            bool hasPywebview = Directory.Exists(sitePackages) && Directory.GetDirectories(sitePackages, "webview*").Length > 0;

            if (hasPywebview && string.Equals(curHash, oldHash, StringComparison.OrdinalIgnoreCase)) return;

            string uv = FindUvExe();
            if (string.IsNullOrEmpty(uv)) return;

            _splash.SetStatus("Syncing desktop & Python dependencies...");
            var psi = new ProcessStartInfo
            {
                FileName = uv,
                Arguments = string.Format("pip install --python \"{0}\" -r \"{1}\"", pyExe, reqFile),
                WorkingDirectory = _workDir,
                UseShellExecute = false,
                CreateNoWindow = hidden
            };
            using (var proc = Process.Start(psi))
            {
                if (proc != null)
                {
                    proc.WaitForExit();
                    if (proc.ExitCode == 0) File.WriteAllText(hashFile, curHash);
                }
            }
        }

        private bool StartDesktopShellAndWaitForWindow()
        {
            string pyw = Path.Combine(_workDir, ".venv", "Scripts", "pythonw.exe");
            if (!File.Exists(pyw)) pyw = Path.Combine(_workDir, ".venv", "Scripts", "python.exe");
            if (!File.Exists(pyw)) return false;

            var psi = new ProcessStartInfo
            {
                FileName = pyw,
                Arguments = "-m app.desktop",
                WorkingDirectory = _workDir,
                UseShellExecute = false,
                CreateNoWindow = true
            };

            _desktopProc = Process.Start(psi);
            if (_desktopProc == null) return false;
            _desktopProc.EnableRaisingEvents = true;
            _desktopProc.Exited += (s, e) => RunOnUi(() => ShutdownAndExit());

            // Keep native SplashForm visible until pywebview renders its native desktop window
            for (int i = 0; i < 100; i++)
            {
                if (_isShuttingDown || _desktopProc.HasExited) return false;
                IntPtr desktopHwnd = NativeWin32.FindWindow(null, Program.DesktopWindowTitle);
                if (desktopHwnd != IntPtr.Zero)
                {
                    Thread.Sleep(150);
                    RunOnUi(() => _splash.Hide());
                    return true;
                }
                Thread.Sleep(100);
            }

            // Fallback: hide splash even if window title hadn't matched cleanly
            RunOnUi(() => _splash.Hide());
            return !_desktopProc.HasExited;
        }

        private void FocusDesktopWindow()
        {
            IntPtr hwnd = NativeWin32.FindWindow(null, Program.DesktopWindowTitle);
            if (hwnd == IntPtr.Zero && _desktopProc != null)
            {
                try
                {
                    _desktopProc.Refresh();
                    hwnd = _desktopProc.MainWindowHandle;
                }
                catch { }
            }
            if (hwnd != IntPtr.Zero)
            {
                NativeWin32.ShowWindow(hwnd, NativeWin32.SW_RESTORE);
                NativeWin32.SetForegroundWindow(hwnd);
            }
        }

        private void ManualUpdateCheck()
        {
            bool changed = CheckAndPromptUpdates(isManual: true);
            UpdateVersionMenuText();
            if (changed)
            {
                ShowBalloon("ganitFlow", "Update applied. Restart ganitFlow to run the updated desktop build.");
            }
        }

        private void OpenWorkDir()
        {
            try { Process.Start("explorer.exe", _workDir); } catch { }
        }

        private void UpdateVersionMenuText()
        {
            RunOnUi(() =>
            {
                _versionItem.Text = "Build: " + _currentVersionLabel;
            });
        }

        private void ShowBalloon(string title, string text)
        {
            RunOnUi(() =>
            {
                try { _trayIcon.ShowBalloonTip(2500, title, text, ToolTipIcon.Info); } catch { }
            });
        }

        private void CleanupProcesses()
        {
            if (_desktopProc != null)
            {
                try
                {
                    if (!_desktopProc.HasExited)
                    {
                        KillProcessTree(_desktopProc.Id);
                    }
                }
                catch { }
                _desktopProc = null;
            }

            try
            {
                if (_trayIcon != null) _trayIcon.Visible = false;
            }
            catch { }
        }

        private void ShutdownAndExit()
        {
            if (_isShuttingDown) return;
            _isShuttingDown = true;
            CleanupProcesses();
            try { if (_splash != null && !_splash.IsDisposed) _splash.Close(); } catch { }
            try { if (_trayIcon != null) _trayIcon.Dispose(); } catch { }
            try { if (_uiMarshaler != null && !_uiMarshaler.IsDisposed) _uiMarshaler.Dispose(); } catch { }
            ExitThread();
        }

        private void RunOnUi(Action action)
        {
            try
            {
                if (_uiMarshaler != null && !_uiMarshaler.IsDisposed && _uiMarshaler.IsHandleCreated)
                {
                    if (_uiMarshaler.InvokeRequired) _uiMarshaler.BeginInvoke(action);
                    else action();
                }
            }
            catch { }
        }

        private static void KillProcessTree(int pid)
        {
            try
            {
                var psi = new ProcessStartInfo
                {
                    FileName = "taskkill.exe",
                    Arguments = string.Format("/T /F /PID {0}", pid),
                    UseShellExecute = false,
                    CreateNoWindow = true
                };
                using (var p = Process.Start(psi))
                {
                    if (p != null) p.WaitForExit(3000);
                }
            }
            catch { }
        }

        private static string FindOllamaExe()
        {
            string localOllama = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "Programs", "Ollama", "ollama.exe"
            );
            if (File.Exists(localOllama)) return localOllama;
            string fromWhere = RunHiddenCapture("where", "ollama", null, 2000);
            if (!string.IsNullOrWhiteSpace(fromWhere))
            {
                string first = fromWhere.Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries)[0].Trim();
                if (File.Exists(first)) return first;
            }
            return null;
        }

        private static string FindUvExe()
        {
            string localUv = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
                ".local", "bin", "uv.exe"
            );
            if (File.Exists(localUv)) return localUv;
            string fromWhere = RunHiddenCapture("where", "uv", null, 2000);
            if (!string.IsNullOrWhiteSpace(fromWhere))
            {
                string first = fromWhere.Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries)[0].Trim();
                if (File.Exists(first)) return first;
            }
            return null;
        }

        private static string RunHiddenCapture(string exe, string args, string cwd, int timeoutMs)
        {
            try
            {
                var psi = new ProcessStartInfo
                {
                    FileName = exe,
                    Arguments = args,
                    UseShellExecute = false,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true,
                    CreateNoWindow = true
                };
                if (!string.IsNullOrEmpty(cwd)) psi.WorkingDirectory = cwd;
                using (var proc = Process.Start(psi))
                {
                    if (proc == null) return null;
                    string output = proc.StandardOutput.ReadToEnd();
                    proc.WaitForExit(timeoutMs);
                    return output;
                }
            }
            catch
            {
                return null;
            }
        }

        private static string Sha256File(string path)
        {
            using (var sha = SHA256.Create())
            using (var stream = File.OpenRead(path))
            {
                byte[] hash = sha.ComputeHash(stream);
                var sb = new StringBuilder(hash.Length * 2);
                foreach (byte b in hash) sb.Append(b.ToString("x2"));
                return sb.ToString();
            }
        }
    }
}
