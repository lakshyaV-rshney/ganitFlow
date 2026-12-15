using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace GanitFlowLauncher
{
    internal static class Program
    {
        internal const string RepoApiSha = "https://api.github.com/repos/lakshyaV-rshney/ganitFlow/commits/main";
        internal const string RepoZipUrl = "https://github.com/lakshyaV-rshney/ganitFlow/archive/refs/heads/main.zip";
        internal const string ServerUrl = "http://127.0.0.1:8000";
        internal const string HealthUrl = "http://127.0.0.1:8000/api/health";
        internal const string OllamaTagsUrl = "http://127.0.0.1:11434/api/tags";
        private const string MutexName = "Local\\ganitFlow_Launcher_SingleInstance";

        [STAThread]
        private static void Main()
        {
            ConfigureTls();
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            bool createdNew;
            using (var mutex = new Mutex(true, MutexName, out createdNew))
            {
                if (!createdNew)
                {
                    // Already running: bring up / focus UI window and exit second instance
                    if (HttpOk(HealthUrl, 1500))
                    {
                        LaunchAppBrowserWindow();
                    }
                    else
                    {
                        MessageBox.Show(
                            "ganitFlow is currently starting in the background.\nCheck your system tray icon near the clock.",
                            "ganitFlow",
                            MessageBoxButtons.OK,
                            MessageBoxIcon.Information
                        );
                    }
                    return;
                }

                var context = new GanitFlowContext();
                Application.Run(context);
            }
        }

        private static void ConfigureTls()
        {
            try
            {
                ServicePointManager.SecurityProtocol = (SecurityProtocolType)12288 | (SecurityProtocolType)3072; // Tls13 | Tls12
            }
            catch
            {
                try { ServicePointManager.SecurityProtocol = (SecurityProtocolType)3072; } catch { }
            }
        }

        internal static bool HttpOk(string url, int timeoutMs)
        {
            try
            {
                var req = (HttpWebRequest)WebRequest.Create(url);
                req.Method = "GET";
                req.Timeout = timeoutMs;
                req.ReadWriteTimeout = timeoutMs;
                using (var resp = (HttpWebResponse)req.GetResponse())
                {
                    return (int)resp.StatusCode == 200;
                }
            }
            catch
            {
                return false;
            }
        }

        internal static string FindChromiumAppBrowser()
        {
            string[] candidates = new[]
            {
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86), "Microsoft", "Edge", "Application", "msedge.exe"),
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "Microsoft", "Edge", "Application", "msedge.exe"),
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "Google", "Chrome", "Application", "chrome.exe"),
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Google", "Chrome", "Application", "chrome.exe")
            };
            foreach (string path in candidates)
            {
                if (!string.IsNullOrEmpty(path) && File.Exists(path)) return path;
            }
            return null;
        }

        internal static Process LaunchAppBrowserWindow()
        {
            string profileDir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "ganitFlow",
                "app_profile"
            );
            Directory.CreateDirectory(profileDir);

            string browser = FindChromiumAppBrowser();
            if (!string.IsNullOrEmpty(browser))
            {
                var psi = new ProcessStartInfo
                {
                    FileName = browser,
                    Arguments = string.Format(
                        "--user-data-dir=\"{0}\" --no-first-run --no-default-browser-check --disable-background-mode --app={1}",
                        profileDir,
                        ServerUrl
                    ),
                    UseShellExecute = false
                };
                return Process.Start(psi);
            }

            Process.Start(new ProcessStartInfo { FileName = ServerUrl, UseShellExecute = true });
            return null;
        }
    }

    internal sealed class SplashForm : Form
    {
        private readonly Label _statusLabel;
        private readonly ProgressBar _progress;

        public SplashForm(Icon appIcon)
        {
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.CenterScreen;
            ShowInTaskbar = false;
            TopMost = true;
            Size = new Size(420, 146);
            BackColor = Color.FromArgb(11, 15, 25);
            DoubleBuffered = true;

            if (appIcon != null) Icon = appIcon;

            var picture = new PictureBox
            {
                Size = new Size(48, 48),
                Location = new Point(22, 26),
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
                ForeColor = Color.FromArgb(248, 250, 252),
                Font = new Font("Segoe UI", 16f, FontStyle.Bold),
                AutoSize = true,
                Location = new Point(84, 24),
                BackColor = Color.Transparent
            };

            var subtitle = new Label
            {
                Text = "AI Visual STEM Explainer Engine",
                ForeColor = Color.FromArgb(148, 163, 184),
                Font = new Font("Segoe UI", 9.5f, FontStyle.Regular),
                AutoSize = true,
                Location = new Point(86, 54),
                BackColor = Color.Transparent
            };

            _statusLabel = new Label
            {
                Text = "Initializing desktop workspace...",
                ForeColor = Color.FromArgb(96, 165, 250),
                Font = new Font("Segoe UI", 9f, FontStyle.Regular),
                Size = new Size(376, 20),
                Location = new Point(22, 92),
                BackColor = Color.Transparent
            };

            _progress = new ProgressBar
            {
                Style = ProgressBarStyle.Marquee,
                MarqueeAnimationSpeed = 24,
                Size = new Size(376, 6),
                Location = new Point(22, 118)
            };

            Controls.Add(picture);
            Controls.Add(title);
            Controls.Add(subtitle);
            Controls.Add(_statusLabel);
            Controls.Add(_progress);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            using (var pen = new Pen(Color.FromArgb(51, 65, 85), 1))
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

        private Process _serverProc;
        private bool _ownsServer;
        private Process _appWindowProc;
        private DateTime _appWindowStartedUtc;
        private System.Threading.Timer _windowMonitorTimer;
        private bool _sawAppWindow;
        private int _zeroWindowTicks;
        private volatile bool _isShuttingDown;
        private string _currentVersionLabel = "local";

        public GanitFlowContext()
        {
            _exeDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
            _installDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "ganitFlow");
            _workDir = File.Exists(Path.Combine(_exeDir, "app", "main.py")) ? _exeDir : _installDir;

            try { _appIcon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); }
            catch { _appIcon = SystemIcons.Application; }

            _versionItem = new ToolStripMenuItem("Version: checking...") { Enabled = false };
            var menu = new ContextMenuStrip();
            menu.Items.Add(new ToolStripMenuItem("Open ganitFlow", null, (s, e) => OpenOrFocusWindow()) { Font = new Font("Segoe UI", 9f, FontStyle.Bold) });
            menu.Items.Add(new ToolStripMenuItem("Check for Updates", null, (s, e) => Task.Run(() => ManualUpdateCheck())));
            menu.Items.Add(new ToolStripMenuItem("Restart Server", null, (s, e) => Task.Run(() => RestartServer())));
            menu.Items.Add(new ToolStripMenuItem("Open Project Folder", null, (s, e) => OpenWorkDir()));
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add(_versionItem);
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add(new ToolStripMenuItem("Exit ganitFlow (Stop Server)", null, (s, e) => ShutdownAndExit()));

            _trayIcon = new NotifyIcon
            {
                Icon = _appIcon,
                Text = "ganitFlow — AI Visual STEM Engine",
                ContextMenuStrip = menu,
                Visible = true
            };
            _trayIcon.DoubleClick += (s, e) => OpenOrFocusWindow();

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

                _splash.SetStatus("Checking GitHub for latest updates...");
                bool updated = CheckAndApplyUpdates(isManual: false);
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

                if (updated && _ownsServer)
                {
                    StopOwnedServer();
                }

                _splash.SetStatus("Checking local AI runtime (Ollama)...");
                EnsureOllamaRunning();

                _splash.SetStatus("Starting ganitFlow engine on port 8000...");
                if (!EnsureServerRunning())
                {
                    RunOnUi(() =>
                    {
                        _splash.Hide();
                        MessageBox.Show(
                            "Could not start the ganitFlow FastAPI server on http://127.0.0.1:8000.\nCheck .env or run Setup_and_Run.bat to inspect logs.",
                            "ganitFlow Startup Error",
                            MessageBoxButtons.OK,
                            MessageBoxIcon.Error
                        );
                    });
                    ShutdownAndExit();
                    return;
                }

                _splash.SetStatus("Launching ganitFlow studio...");
                UpdateVersionMenuText();
                Thread.Sleep(250);
                RunOnUi(() =>
                {
                    _splash.Hide();
                    LaunchTrackedAppWindow();
                });
            }
            catch (Exception ex)
            {
                RunOnUi(() =>
                {
                    _splash.Hide();
                    MessageBox.Show(
                        "Startup error:\n" + ex.Message,
                        "ganitFlow",
                        MessageBoxButtons.OK,
                        MessageBoxIcon.Error
                    );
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
            string py = Path.Combine(_workDir, ".venv", "Scripts", "python.exe");
            if (!File.Exists(py)) return true;

            string ollama = FindOllamaExe();
            if (string.IsNullOrEmpty(ollama)) return true;

            string listOut = RunHiddenCapture(ollama, "list", _workDir, 5000);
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

        private bool CheckAndApplyUpdates(bool isManual)
        {
            string remoteSha = FetchRemoteMainSha();
            string gitDir = Path.Combine(_workDir, ".git");

            // Case 1: Git developer checkout — fast-forward pull only if working tree is completely clean
            if (Directory.Exists(gitDir) && File.Exists(Path.Combine(_workDir, "app", "main.py")))
            {
                string headSha = RunHiddenCapture("git", "rev-parse --short HEAD", _workDir, 3000);
                if (!string.IsNullOrEmpty(headSha)) _currentVersionLabel = headSha.Trim();

                string dirty = RunHiddenCapture("git", "status --porcelain", _workDir, 3000);
                if (!string.IsNullOrWhiteSpace(dirty))
                {
                    if (isManual) ShowBalloon("ganitFlow", "Local dev workspace has uncommitted edits; skipped auto-pull.");
                    return false;
                }

                RunHiddenCapture("git", "fetch origin main --quiet", _workDir, 8000);
                string behindStr = RunHiddenCapture("git", "rev-list HEAD..origin/main --count", _workDir, 3000);
                int behind = 0;
                int.TryParse((behindStr ?? "").Trim(), out behind);
                if (behind > 0)
                {
                    _splash.SetStatus(string.Format("Pulling {0} update commit(s)...", behind));
                    RunHiddenCapture("git", "pull --ff-only origin main", _workDir, 15000);
                    string newHead = RunHiddenCapture("git", "rev-parse --short HEAD", _workDir, 3000);
                    if (!string.IsNullOrEmpty(newHead)) _currentVersionLabel = newHead.Trim();
                    SyncRequirementsIfNeeded(hidden: true);
                    if (isManual) ShowBalloon("ganitFlow Updated", "Pulled latest changes (" + _currentVersionLabel + ").");
                    return true;
                }

                if (isManual) ShowBalloon("ganitFlow", "Up to date (" + _currentVersionLabel + ").");
                return false;
            }

            // Case 2: Standalone install (%LOCALAPPDATA%\ganitFlow)
            string verFile = Path.Combine(_workDir, ".ganitflow_version");
            string localSha = File.Exists(verFile) ? File.ReadAllText(verFile).Trim() : "";
            if (!string.IsNullOrEmpty(localSha))
            {
                _currentVersionLabel = localSha.Substring(0, Math.Min(7, localSha.Length));
            }

            bool missingCore = !File.Exists(Path.Combine(_workDir, "app", "main.py"));
            bool hasNewCommit = !string.IsNullOrEmpty(remoteSha) && !string.Equals(remoteSha, localSha, StringComparison.OrdinalIgnoreCase);

            if (!missingCore && !hasNewCommit)
            {
                if (isManual) ShowBalloon("ganitFlow", "Already on latest build (" + _currentVersionLabel + ").");
                return false;
            }

            string shortSha = !string.IsNullOrEmpty(remoteSha)
                ? remoteSha.Substring(0, Math.Min(7, remoteSha.Length))
                : "main";
            _splash.SetStatus(missingCore
                ? "Downloading ganitFlow studio (" + shortSha + ")..."
                : "Updating ganitFlow to " + shortSha + "...");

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
                    _currentVersionLabel = shortSha;
                }
                SyncRequirementsIfNeeded(hidden: true);
                if (isManual) ShowBalloon("ganitFlow Updated", "Updated cleanly to " + _currentVersionLabel + ".");
                return true;
            }
            catch (Exception ex)
            {
                if (missingCore) throw new InvalidOperationException("Initial download failed: " + ex.Message, ex);
                if (isManual) ShowBalloon("ganitFlow Update", "Could not reach GitHub; keeping local copy.");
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
            var preserveRoots = new Regex(@"^(\.env|\.venv|lessons|temp|app_profile|\.ganitflow_version|\.ganitflow_req_hash)([\\/]|$)", RegexOptions.IgnoreCase);

            foreach (string file in Directory.GetFiles(srcRoot, "*", SearchOption.AllDirectories))
            {
                string rel = file.Substring(srcRoot.Length).TrimStart(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
                if (preserveRoots.IsMatch(rel)) continue;

                string destFile = Path.Combine(dstRoot, rel);
                if (string.Equals(Path.GetFullPath(destFile), runningExe, StringComparison.OrdinalIgnoreCase))
                {
                    // Skip overwriting the currently executing ganitFlow.exe binary while running
                    continue;
                }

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
                req.Timeout = 3500;
                req.ReadWriteTimeout = 3500;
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
            if (string.Equals(curHash, oldHash, StringComparison.OrdinalIgnoreCase)) return;

            string uv = FindUvExe();
            if (string.IsNullOrEmpty(uv)) return;

            _splash.SetStatus("Syncing updated Python packages...");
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

        private void EnsureOllamaRunning()
        {
            if (Program.HttpOk(Program.OllamaTagsUrl, 1500)) return;
            string ollama = FindOllamaExe();
            if (string.IsNullOrEmpty(ollama)) return;

            var psi = new ProcessStartInfo
            {
                FileName = ollama,
                Arguments = "serve",
                WorkingDirectory = _workDir,
                UseShellExecute = false,
                CreateNoWindow = true
            };
            try { Process.Start(psi); } catch { return; }

            for (int i = 0; i < 30; i++)
            {
                if (Program.HttpOk(Program.OllamaTagsUrl, 1000)) return;
                Thread.Sleep(500);
            }
        }

        private bool EnsureServerRunning()
        {
            if (Program.HttpOk(Program.HealthUrl, 1500))
            {
                _ownsServer = false;
                return true;
            }

            string uvicorn = Path.Combine(_workDir, ".venv", "Scripts", "uvicorn.exe");
            string pyExe = Path.Combine(_workDir, ".venv", "Scripts", "python.exe");
            string file = File.Exists(uvicorn) ? uvicorn : pyExe;
            string args = File.Exists(uvicorn)
                ? "app.main:app --host 127.0.0.1 --port 8000"
                : "-m uvicorn app.main:app --host 127.0.0.1 --port 8000";

            if (!File.Exists(file)) return false;

            var psi = new ProcessStartInfo
            {
                FileName = file,
                Arguments = args,
                WorkingDirectory = _workDir,
                UseShellExecute = false,
                CreateNoWindow = true
            };
            _serverProc = Process.Start(psi);
            _ownsServer = _serverProc != null;

            for (int i = 0; i < 60; i++)
            {
                if (_serverProc != null && _serverProc.HasExited) return false;
                if (Program.HttpOk(Program.HealthUrl, 1000)) return true;
                Thread.Sleep(500);
            }
            return false;
        }

        private void LaunchTrackedAppWindow()
        {
            try
            {
                StopWindowMonitor();
                _sawAppWindow = false;
                _zeroWindowTicks = 0;
                _appWindowStartedUtc = DateTime.UtcNow;
                _appWindowProc = Program.LaunchAppBrowserWindow();
                if (_appWindowProc != null)
                {
                    _windowMonitorTimer = new System.Threading.Timer(MonitorAppWindowTick, null, 500, 500);
                }
                else
                {
                    ShowBalloon("ganitFlow", "Running in system tray on http://127.0.0.1:8000");
                }
            }
            catch
            {
                ShowBalloon("ganitFlow", "Running in system tray on http://127.0.0.1:8000");
            }
        }

        private void StopWindowMonitor()
        {
            var timer = _windowMonitorTimer;
            _windowMonitorTimer = null;
            if (timer != null)
            {
                try { timer.Dispose(); } catch { }
            }
        }

        private void MonitorAppWindowTick(object state)
        {
            if (_isShuttingDown || _appWindowProc == null) return;
            try
            {
                _appWindowProc.Refresh();
                if (_appWindowProc.HasExited)
                {
                    StopWindowMonitor();
                    TimeSpan lived = DateTime.UtcNow - _appWindowStartedUtc;
                    if (_sawAppWindow || lived.TotalSeconds >= 4.0)
                    {
                        RunOnUi(() => ShutdownAndExit());
                    }
                    else
                    {
                        RunOnUi(() => ShowBalloon("ganitFlow", "App running in system tray. Right-click tray icon to exit."));
                    }
                    return;
                }

                if (_appWindowProc.MainWindowHandle != IntPtr.Zero)
                {
                    _sawAppWindow = true;
                    _zeroWindowTicks = 0;
                }
                else if (_sawAppWindow)
                {
                    _zeroWindowTicks++;
                    // Wait 1.5s (3 ticks) after window disappears in case Edge stays resident in background
                    if (_zeroWindowTicks >= 3)
                    {
                        StopWindowMonitor();
                        RunOnUi(() => ShutdownAndExit());
                    }
                }
            }
            catch { }
        }

        private void OpenOrFocusWindow()
        {
            if (_isShuttingDown) return;
            if (!Program.HttpOk(Program.HealthUrl, 1200))
            {
                Task.Run(() => EnsureServerRunning());
            }
            LaunchTrackedAppWindow();
        }

        private void ManualUpdateCheck()
        {
            bool changed = CheckAndApplyUpdates(isManual: true);
            UpdateVersionMenuText();
            if (changed && _ownsServer)
            {
                RestartServer();
            }
        }

        private void RestartServer()
        {
            StopOwnedServer();
            if (EnsureServerRunning())
            {
                ShowBalloon("ganitFlow", "Server restarted cleanly on port 8000.");
            }
            else
            {
                ShowBalloon("ganitFlow", "Failed to restart server on port 8000.");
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
                _versionItem.Text = "Build: " + _currentVersionLabel + (_ownsServer ? " (managed)" : " (attached)");
            });
        }

        private void ShowBalloon(string title, string text)
        {
            RunOnUi(() =>
            {
                try { _trayIcon.ShowBalloonTip(2500, title, text, ToolTipIcon.Info); } catch { }
            });
        }

        private void StopOwnedServer()
        {
            if (_ownsServer && _serverProc != null)
            {
                try
                {
                    if (!_serverProc.HasExited)
                    {
                        KillProcessTree(_serverProc.Id);
                    }
                }
                catch { }
                _serverProc = null;
                _ownsServer = false;
            }
        }

        private void CleanupProcesses()
        {
            StopOwnedServer();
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
            StopWindowMonitor();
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
