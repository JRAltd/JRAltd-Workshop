using System;
using System.Diagnostics;
using System.Drawing;
using System.Threading;
using System.Windows.Forms;
using AegisShield.Models;

namespace AegisShield.Services
{
    public sealed class WindowsTrayNotifier : IDisposable
    {
        private readonly string _dashboardUrl;
        private readonly Func<
            System.Threading.Tasks.Task<(bool Success, string Message, int RemovedCount)>> _emergencyClearCallback;
        private readonly Action _requestShutdown;

        private Thread? _staThread;
        private ApplicationContext? _appContext;
        private NotifyIcon? _notifyIcon;
        private readonly ManualResetEventSlim _readyEvent = new ManualResetEventSlim(false);

        public WindowsTrayNotifier(
            string dashboardUrl,
            Func<System.Threading.Tasks.Task<(bool Success, string Message, int RemovedCount)>> emergencyClearCallback,
            Action requestShutdown)
        {
            _dashboardUrl = dashboardUrl;
            _emergencyClearCallback = emergencyClearCallback;
            _requestShutdown = requestShutdown;
        }

        public void Start()
        {
            _staThread = new Thread(RunStaLoop)
            {
                IsBackground = true,
                Name = "AegisShield-TraySTA"
            };
            _staThread.SetApartmentState(ApartmentState.STA);
            _staThread.Start();
            _readyEvent.Wait(TimeSpan.FromSeconds(3));
        }

        private void RunStaLoop()
        {
            try
            {
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);

                ContextMenuStrip menu = new ContextMenuStrip();

                ToolStripMenuItem openItem = new ToolStripMenuItem("Open AegisShield Dashboard");
                openItem.Font = new Font(openItem.Font, FontStyle.Bold);
                openItem.Click += (_, _) => OpenBrowser(_dashboardUrl);
                menu.Items.Add(openItem);

                if (!FirewallDefenseService.IsRunningAsAdministrator())
                {
                    ToolStripMenuItem elevateItem = new ToolStripMenuItem("Relaunch as Administrator (Enable Firewall Blocking)");
                    elevateItem.Click += (_, _) => TryRelaunchAsAdmin();
                    menu.Items.Add(elevateItem);
                }

                menu.Items.Add(new ToolStripSeparator());

                ToolStripMenuItem clearFwItem = new ToolStripMenuItem("Emergency: Clear All AegisShield Firewall Rules");
                clearFwItem.Click += async (_, _) =>
                {
                    var (_, msg, _) = await _emergencyClearCallback();
                    ShowNotification("AegisShield Firewall Reset", msg, AlertSeverity.Info);
                };
                menu.Items.Add(clearFwItem);

                menu.Items.Add(new ToolStripSeparator());

                ToolStripMenuItem exitItem = new ToolStripMenuItem("Exit AegisShield");
                exitItem.Click += (_, _) =>
                {
                    _requestShutdown();
                };
                menu.Items.Add(exitItem);

                Icon trayIcon = SystemIcons.Shield;
                try
                {
                    string? exePath = Process.GetCurrentProcess().MainModule?.FileName;
                    if (!string.IsNullOrEmpty(exePath))
                    {
                        Icon? associated = Icon.ExtractAssociatedIcon(exePath);
                        if (associated != null)
                        {
                            trayIcon = associated;
                        }
                    }
                }
                catch { }

                _notifyIcon = new NotifyIcon
                {
                    Icon = trayIcon,
                    Text = "AegisShield — Local AI & Network Defense",
                    ContextMenuStrip = menu,
                    Visible = true
                };

                _notifyIcon.DoubleClick += (_, _) => OpenBrowser(_dashboardUrl);
                _notifyIcon.BalloonTipClicked += (_, _) => OpenBrowser(_dashboardUrl);

                _appContext = new ApplicationContext();
                _readyEvent.Set();
                Application.Run(_appContext);
            }
            catch
            {
                _readyEvent.Set();
            }
        }

        public void ShowNotification(string title, string message, AlertSeverity severity)
        {
            NotifyIcon? icon = _notifyIcon;
            if (icon == null)
                return;

            ToolTipIcon tipIcon = severity switch
            {
                AlertSeverity.Critical => ToolTipIcon.Error,
                AlertSeverity.High => ToolTipIcon.Warning,
                AlertSeverity.Medium => ToolTipIcon.Warning,
                _ => ToolTipIcon.Info
            };

            try
            {
                icon.ShowBalloonTip(
                    5000,
                    Truncate(title, 60),
                    Truncate(message, 200),
                    tipIcon);
            }
            catch
            {
                // Ignore balloon errors on headless sessions
            }
        }

        public static void OpenBrowser(string url)
        {
            try
            {
                Process.Start(new ProcessStartInfo
                {
                    FileName = url,
                    UseShellExecute = true
                });
            }
            catch { }
        }

        public static bool TryRelaunchAsAdmin()
        {
            try
            {
                string? exe = Process.GetCurrentProcess().MainModule?.FileName;
                if (string.IsNullOrEmpty(exe))
                    return false;

                Process.Start(new ProcessStartInfo
                {
                    FileName = exe,
                    Arguments = "--open",
                    UseShellExecute = true,
                    Verb = "runas"
                });
                return true;
            }
            catch
            {
                return false;
            }
        }

        private static string Truncate(string s, int max)
        {
            if (string.IsNullOrEmpty(s)) return string.Empty;
            return s.Length <= max ? s : s.Substring(0, max - 1) + "…";
        }

        public void Dispose()
        {
            try
            {
                if (_notifyIcon != null)
                {
                    _notifyIcon.Visible = false;
                    _notifyIcon.Dispose();
                    _notifyIcon = null;
                }
                _appContext?.ExitThread();
            }
            catch { }
        }
    }
}
