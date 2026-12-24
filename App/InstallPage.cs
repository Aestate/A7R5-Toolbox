using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using System.Text.Json;
using static A7R5Toolbox.Values;

namespace A7R5Toolbox;

public sealed partial class MainWindow
{
#if DEBUG
    private ComboBox? demoInstall;
    private Func<string, Task>? demoReview;
#endif
    private readonly SetupClient setup = new(Path.Combine(AppContext.BaseDirectory, "A7R5Setup.exe"));
    private static string InstallData()
    {
#if DEBUG
        if (PreviewDir != null) return PreviewDir;
#endif
        return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"A7RVToolbox");
    }
    private string? installBatch;
    private async Task Visit(int index)
    {
        // Called from Guard. Navigate ignores the programmatic selection while busy.
        Nav.SelectedIndex = index;
        await OpenPage(index);
    }
    private Task ShowInstall(string batch)
    {
        installBatch = batch;
        return Visit(FirstInstallPreference.InstallTab);
    }
    private async Task InstallPage()
    {
        Header(Lang.Get("HistoryPage.HistoryPage.16"), Lang.Get("InstallPage.InstallPage.1"));
        string? preferred = installBatch;
        installBatch = null;
        var choice = InstallPreference.Read();
        var flow = NewFlow();
        // A preference or alias helps route the user. Neither verifies the connected camera.
        bool HasReceipt() => active != null && flow.Records().Any(j => j.Camera == active && j.IsPrepared);
        // The previous answer belongs to this PC. A correction applies only to this view and camera.
        string? stockFor = null, confirmedFor = null;
        bool Stock() => active != null && profiles[active] == "4.00";
        bool ReviewFirst() => HasReceipt() || (active != null && (active == confirmedFor || !Stock())) ||
            (choice?.Partition1Prepared == true && (active == null || stockFor != active));
        bool returning = !flow.Blocked(active) && ReviewFirst();
        var mode = new ComboBox
        {
            ItemsSource = new[] { Lang.Get("InstallPage.InstallPage.2"), Lang.Get("InstallPage.InstallPage.3"), Lang.Get("InstallPage.InstallPage.4") },
            SelectedIndex = returning ? 1 : 0, MinWidth = 326, VerticalAlignment = VerticalAlignment.Center
        };
#if DEBUG
        if (PreviewDir != null) demoInstall = mode;
#endif
        var content = Stack();
        string recorded = choice?.Guidance switch
        {
            FirstInstallPreference.Completed => Lang.Get("FirstInstallWelcome.AskFirstInstall.1"),
            FirstInstallPreference.NotDone => Lang.Get("FirstInstallWelcome.AskFirstInstall.3"),
            FirstInstallPreference.Unsure => Lang.Get("FirstInstallWelcome.AskFirstInstall.5"),
            FirstInstallPreference.Skipped => Lang.Get("FirstInstallWelcome.AskFirstInstall.7"),
            _ => choice?.Partition1Prepared switch { true => Lang.Get("InstallPage.InstallPage.5"), false => Lang.Get("InstallPage.InstallPage.6"), _ => Lang.Get("InstallPage.InstallPage.7") }
        };
        // Keep the existing mode selector, including its SelectionChanged guard.
        var progress = Note(Lang.Get("InstallPage.InstallPage.9") + recorded);
        void RefreshProgress()
        {
            progress.Text = flow.Blocked(active) ? Lang.Get("InstallPage.Path.Pending")
                : HasReceipt() ? Lang.Get("InstallPage.Path.Prepared")
                : active != null && active == confirmedFor ? Lang.Get("InstallPage.Path.Confirmed")
                : Stock() && stockFor == active ? Lang.Get("InstallPage.Path.CurrentStock")
                : Lang.Get("InstallPage.InstallPage.9") + recorded;
        }
        RefreshProgress();
        var help = ActionButton(Lang.Get("InstallPage.InstallPage.12"), async () =>
        {
            await Dialog(Lang.Get("InstallPage.InstallPage.13"), Stack(
                Note(progress.Text),
                Note(Lang.Get("InstallPage.InstallPage.14")),
                Note(Lang.Get("InstallPage.InstallPage.15"))));
        });
        var modeRow = SetupTools(mode, help, ActionButton(Lang.Get("InstallPage.InstallPage.10"), CorrectFirstInstall));
        void HeaderLayout() => modeRow.Orientation =
            TextScale > 1.25 || Root.ActualWidth < 780 * TextScale ? Orientation.Vertical : Orientation.Horizontal;
        modeRow.SizeChanged += (_, _) => HeaderLayout();
        reflowPage = HeaderLayout;
        HeaderLayout();
        Other.Children.Add(modeRow);
        Other.Children.Add(content);
        async Task ShowStock()
        {
            flow.RequireClear(active);
            if (!Stock() || HasReceipt()) return;
            confirmedFor = null;
            stockFor = active;
            mode.SelectedIndex = 0;
            content.Children.Clear();
            RefreshProgress();
            await Intro();
            Scroller.ChangeView(null, 0, null, true);
        }
        void ShowReview()
        {
            string camera = active!;
            bool receipt = HasReceipt();
            bool needSetup = Stock() && !ReviewFirst();
            var steps = Stack(TitleText(Lang.F("InstallPage.CardGuide.6", camera, profiles[camera])),
                Note(Lang.Get(receipt ? "InstallPage.Resume.Receipt" :
                    needSetup ? "InstallPage.Path.BeforeCard" : "InstallPage.Resume.Check")));
            if (needSetup)
                steps.Children.Add(ActionButton(Lang.Get("InstallPage.Path.Back"), ShowStock, true));
            steps.Children.Add(ActionButton(Lang.Get(needSetup ? "InstallPage.Path.Review" : "InstallPage.InstallPage.61"), async () =>
            {
                if (await Dialog(Lang.Get("InstallPage.InstallPage.62"), Stack(
                        TitleText(camera), Note(Lang.Get("InstallPage.InstallPage.63")),
                        Note(Lang.Get("InstallPage.InstallPage.64"))),
                        Lang.Get("InstallPage.InstallPage.65")) != ContentDialogResult.Primary) return;
                if (camera != active) return;
                flow.RequireClear(camera);
                confirmedFor = camera;
                stockFor = null;
                // Confirming an existing receipt should have the same effect as confirming it immediately.
                if (HasReceipt() && choice?.Partition1Prepared != true)
                {
                    var preference = InstallPreference;
                    preference.Answer(true);
                    if (!preference.Saved)
                        Tell(Lang.Get("FirstInstallWelcome.AskFirstInstall.13"),
                            Lang.Get("FirstInstallWelcome.AskFirstInstall.14"), InfoBarSeverity.Warning);
                }
                mode.SelectedIndex = 1;
                RefreshProgress();
                content.Children.Clear();
                await CardGuide(content, preferred);
            }, !needSetup));
            if (Stock() && !receipt && !needSetup)
                steps.Children.Add(ActionButton(Lang.Get("InstallPage.Path.Stock"), ShowStock));
            steps.Children.Add(ActionButton(Lang.Get("InstallPage.CardGuide.7"), () => Visit(4)));
            steps.Children.Add(ActionButton(Lang.Get("InstallPage.InstallPage.124"), () => Visit(3)));
            content.Children.Add(Card(steps));
        }
        async Task Routine()
        {
            // No card actions until the current camera has been reviewed, including manual tab changes.
            if (active != null && !flow.Blocked(active)) ShowReview();
            else await CardGuide(content, preferred);
        }
        async Task Intro()
        {
            static Border Tag(string label) => SetupTag(label);
            static Grid Panel(FrameworkElement left, FrameworkElement right) => SetupLine(left, right);
            static StackPanel LabelRow(string glyph, string title) =>
                Row(new FontIcon { Glyph = glyph, FontSize = 18, Foreground = ColorOf("Ink") }, TitleText(title));

            // Put the interruption card at the top of the firmware/install page,
            // next to the camera; no need to visit the maintenance Drivers page.
            // The host is refreshed in place with the same record read as the
            // bottom list, so a new/updated/re-associated task never leaves a
            // stale card or stale buttons above it.
            var pendingHost = Stack();
            content.Children.Add(pendingHost);
            InstallJob? pending = null;
            void RefreshPendingCard()
            {
                pending = flow.Records().FirstOrDefault(job => job.Affects(active));
                pendingHost.Children.Clear();
                var card = PendingRecoveryCard(flow);
                if (card != null) pendingHost.Children.Add(card);
            }
            RefreshPendingCard();
            bool review = pending == null && active != null && ReviewFirst();
            if (review) ShowReview();
            bool showConnection = !review || (Stock() && !HasReceipt());
            var bundled = InstallRuntime.BundledArchive(AppContext.BaseDirectory);
            var tasks = Stack();
            var nativeText = Note(flow.Runtime.Installed ? Lang.Get("InstallPage.InstallPage.16") :
                bundled != null ? (flow.Runtime.Exists ? Lang.Get("InstallPage.InstallPage.17") : Lang.Get("InstallPage.InstallPage.18")) :
                flow.Runtime.Exists ? Lang.Get("InstallPage.InstallPage.19") :
                Lang.Get("InstallPage.InstallPage.20"));
            var nativeStatus = Tag("");
            var live = ConnectionTag(pending != null);
            void PaintSteps(bool valid, bool damaged)
            {
                ColorSetupTag(nativeStatus, valid ? SetupTone.Verified : damaged ? SetupTone.Attention :
                    pending == null ? SetupTone.Current : SetupTone.Neutral);
                ColorSetupTag(live, valid && pending == null ? SetupTone.Current : SetupTone.Neutral);
            }
            void CheckingComponent()
            {
                ((TextBlock)nativeStatus.Child).Text = Lang.Get("InstallPage.Progress.Checking");
                PaintSteps(false, false);
            }
            bool verified = false, broken = flow.Runtime.Exists && !flow.Runtime.Installed;
            var nativeActions = Stack();
            var stage = new ProgressBar { IsIndeterminate = true, Visibility = Visibility.Collapsed };
            bool connected = false;
            bool driverReady = false;
            Button install = null!;
            Button probe = null!;
            // Once a preparation/check/install action has produced a result or
            // cancellation message, an in-place record refresh must not replace
            // it with generic "check connection" text.
            bool actionStatusSticky = false;
            var pictures=Stack();
            var evidence=Note(Lang.Get("InstallPage.InstallPage.21"));
            var freshness=new DispatcherTimer{Interval=TimeSpan.FromMinutes(2)};
            Action? clearProbeDisplay = null;
            void ResetEvidence()
            {
                freshness.Stop();
                clearProbeDisplay?.Invoke();
                clearProbeDisplay = null;
                connected=driverReady=false;
                install.IsEnabled=false;
                install.Visibility=Visibility.Collapsed;
                pictures.Children.Clear();
                evidence.Text=Lang.Get("InstallPage.InstallPage.22");
            }
            async Task SelfCheck()
            {
                ResetEvidence(); verified=false;
                CheckingComponent();
                try
                {
                    nativeText.Text = Lang.Get("InstallPage.InstallPage.23");
                    var result = await flow.Run("info", s => nativeText.Text = Lang.Message(s));
                    nativeText.Text = Lang.Message(result.TextOf("message"));
                    verified = result.GetProperty("task_complete").GetBoolean();
                    if (!verified) throw new InvalidDataException(nativeText.Text);
                    broken = false;
                }
                catch (IOException e) when ((e.InnerException?.HResult & 0xffff) is 32 or 33)
                { nativeText.Text = Lang.Message(e.Message); throw; }
                catch
                {
                    broken = true;
                    nativeText.Text = Lang.Get("InstallPage.InstallPage.24");
                    throw;
                }
                finally { ComponentButtons(); }
            }
            async Task Acquire(bool fromFile)
            {
                string? zip = fromFile ? null : bundled;
                if (fromFile)
                {
                    zip = await SelectFile(".zip");
                    if (zip == null) return;
                    LocalFolder(Path.GetDirectoryName(zip)!);
                }
                bool repair = flow.Runtime.Exists;
                if (repair && await Dialog(Lang.Get("InstallPage.InstallPage.25"), Lang.Get("InstallPage.InstallPage.26"), Lang.Get("InstallPage.InstallPage.27")) != ContentDialogResult.Primary) return;
                stage.Visibility = Visibility.Visible;
                ResetEvidence(); verified=false;
                CheckingComponent();
                try
                {
                    await flow.Runtime.Acquire(zip, new Progress<int>(n => { if (!verified) nativeText.Text = Lang.F("InstallPage.InstallPage.28", n); }), CancellationToken.None, repair);
                    await SelfCheck();
                }
                catch
                {
                    if (!verified && !flow.Runtime.Installed)
                        nativeText.Text = Lang.Get("InstallPage.InstallPage.29");
                    throw;
                }
                finally { stage.Visibility = Visibility.Collapsed; ComponentButtons(); }
            }
            void ComponentButtons()
            {
                nativeActions.Children.Clear();
                ((TextBlock)nativeStatus.Child).Text = verified ? Lang.Get("InstallPage.InstallPage.30") : broken ? Lang.Get("InstallPage.InstallPage.31") :
                    flow.Runtime.Installed ? Lang.Get("InstallPage.InstallPage.32") : Lang.Get("InstallPage.InstallPage.33");
                PaintSteps(verified, broken);
                if (broken || !flow.Runtime.Installed)
                    nativeActions.Children.Add(Row(ActionButton(bundled != null ?
                        (flow.Runtime.Exists ? Lang.Get("InstallPage.InstallPage.34") : Lang.Get("InstallPage.InstallPage.35")) :
                        (flow.Runtime.Exists ? Lang.Get("InstallPage.InstallPage.36") : Lang.Get("InstallPage.InstallPage.37")), () => Acquire(false), true),
                        ActionButton(flow.Runtime.Exists ? Lang.Get("InstallPage.InstallPage.38") : Lang.Get("InstallPage.InstallPage.39"), () => Acquire(true))));
                if (flow.Runtime.Installed)
                    nativeActions.Children.Add(ActionButton(Lang.Get("InstallPage.InstallPage.40"), SelfCheck));
            }
            ComponentButtons();
            var setupPanel = Stack();
            if (showConnection)
            {
                setupPanel.Children.Add(Panel(LabelRow("\uE8B7", Lang.Get("InstallPage.InstallPage.41")), nativeStatus));
                setupPanel.Children.Add(nativeText);
                setupPanel.Children.Add(nativeActions);
                setupPanel.Children.Add(stage);
                setupPanel.Children.Add(Note(Lang.Get("InstallPage.InstallPage.42")));
                setupPanel.Children.Add(SetupDivider());
            }

            var installText = Note(Lang.Get("InstallPage.InstallPage.43"));
            if (pending != null)
                installText.Text = pending.Feedback != null ? Lang.Message(pending.Message) : Lang.Get("InstallPage.InstallPage.46");
            var proceed = Stack();
            install = ActionButton(Lang.Get("InstallPage.InstallPage.47"), async () =>
            {
                flow.RequireClear(active);
                if (active == null || profiles[active] != "4.00")
                    throw new InvalidDataException(Lang.Get("InstallPage.InstallPage.48"));
                if (!flow.Runtime.Installed || !connected || !driverReady || broken) throw new InvalidDataException(Lang.Get("InstallPage.InstallPage.49"));
                if (await Dialog(Lang.Get("InstallPage.InstallPage.50"), Stack(TitleText((active ?? Lang.Get("InstallJobs.Description.1")) + Lang.Get("InstallPage.InstallPage.51")),
                    Note(Lang.Get("InstallPage.InstallPage.52")),
                    Note(Lang.Get("InstallPage.InstallPage.53")),
                    Note(Lang.Get("InstallPage.InstallPage.54")),
                    Note(Lang.Get("InstallPage.InstallPage.55"))), Lang.Get("InstallPage.InstallPage.56")) != ContentDialogResult.Primary) return;
                if(!connected || flow.Blocked(active)) throw new InvalidDataException(Lang.Get("InstallPage.InstallPage.57"));
                actionStatusSticky = true;
                ResetEvidence();
                proceed.Children.Clear();
                ((TextBlock)live.Child).Text = Lang.Get("InstallPage.InstallPage.58");
                try
                {
                    await flow.Run("install", s => installText.Text = Lang.Message(s), approved:true, camera:active);
                    bool complete = flow.LastInstall?.IsPrepared == true;
                    ((TextBlock)live.Child).Text = complete ? Lang.Get("InstallJobs.Load.5") : Lang.Get("InstallPage.InstallPage.59");
                    installText.Text = Lang.Message(flow.LastInstall?.Message ?? Lang.Get("InstallPage.InstallPage.60"));
                    if (complete)
                        proceed.Children.Add(ActionButton(Lang.Get("InstallPage.InstallPage.61"), async () =>
                        {
                            if (await Dialog(Lang.Get("InstallPage.InstallPage.62"), Stack(
                                Note(Lang.Get("InstallPage.InstallPage.63")),
                                Note(Lang.Get("InstallPage.InstallPage.64"))),
                                Lang.Get("InstallPage.InstallPage.65")) != ContentDialogResult.Primary) return;
                            InstallPreference.Answer(true);
                            mode.SelectedIndex = 1;
                            content.Children.Clear();
                            await CardGuide(content, preferred);
                        }, true));
                }
                catch (System.ComponentModel.Win32Exception e) when (e.NativeErrorCode == 1223)
                { ((TextBlock)live.Child).Text = Lang.Get("InstallPage.InstallPage.66"); installText.Text = Lang.Get("InstallPage.InstallPage.67"); }
                catch
                { ((TextBlock)live.Child).Text = Lang.Get("InstallPage.InstallPage.68"); installText.Text = Lang.Get("InstallPage.InstallPage.69"); throw; }
                finally { RefreshAll(); }
            }, true);
            void ClearProbeDisplay()
            {
                ((TextBlock)live.Child).Text = Lang.Get("InstallPage.InstallPage.44");
                installText.Text = Lang.Get("InstallPage.InstallPage.43");
            }
            async Task PrepareDrivers()
            {
                flow.RequireClear(active);
                if (active == null || profiles[active] != "4.00")
                    throw new InvalidDataException(Lang.Get("InstallPage.InstallPage.48"));
                if (pending != null) throw new InvalidDataException(Lang.Get("InstallPage.InstallPage.49"));
                if (!flow.Runtime.Installed || broken) throw new InvalidDataException(Lang.Get("InstallPage.InstallPage.49"));
                if (await Dialog(Lang.Get("InstallPage.Driver.ConfirmTitle"), Stack(
                    TitleText(Lang.Get("InstallPage.Driver.ConfirmTitle")),
                    Note(Lang.Get("InstallPage.Driver.Confirm1")),
                    Note(Lang.Get("InstallPage.Driver.Confirm2")),
                    Note(Lang.Get("InstallPage.Driver.Confirm3"))),
                    Lang.Get("InstallPage.Driver.ConfirmGo")) != ContentDialogResult.Primary) return;
                actionStatusSticky = true;
                ResetEvidence();
                ((TextBlock)live.Child).Text = Lang.Get("InstallPage.Driver.Working");
                installText.Text = Lang.Get("InstallPage.Driver.WorkingHint");
                evidence.Text = Lang.Get("InstallPage.Driver.EvidenceWorking");
                stage.Visibility = Visibility.Visible;
                try
                {
                    var result = await flow.Run("prepare", s => installText.Text = Lang.Message(s), approved: true, camera: active);
                    bool ok = result.TextOf("state") == "driver-ready" &&
                        result.TryGetProperty("task_complete", out var done) && done.GetBoolean();
                    if (!ok) throw new InvalidDataException(Lang.Message(result.TextOf("message")));
                    connected = true;
                    driverReady = true;
                    ((TextBlock)live.Child).Text = Lang.Get("InstallPage.Driver.Ready");
                    installText.Text = Lang.Message(result.TextOf("message"));
                    evidence.Text = $"{DateTime.Now:HH:mm:ss}   ·   {Lang.Get("InstallPage.Driver.Evidence")}";
                    pictures.Children.Clear();
                    pictures.Children.Add(Note(Lang.Get("InstallPage.Driver.Done")));
                    install.IsEnabled = true;
                    install.Visibility = Show(true);
                    freshness.Start();
                }
                catch (System.ComponentModel.Win32Exception e) when (e.NativeErrorCode == 1223)
                {
                    ((TextBlock)live.Child).Text = Lang.Get("InstallPage.Driver.Cancelled");
                    installText.Text = Lang.Get("InstallPage.Driver.CancelledHint");
                }
                catch
                {
                    ((TextBlock)live.Child).Text = Lang.Get("InstallPage.Driver.Failed");
                    installText.Text = Lang.Get("InstallPage.Driver.FailedHint");
                    throw;
                }
                finally { stage.Visibility = Visibility.Collapsed; }
            }
            freshness.Tick+=(_,_)=>{actionStatusSticky = true; ResetEvidence(); clearProbeDisplay=ClearProbeDisplay; ((TextBlock)live.Child).Text=Lang.Get("InstallPage.InstallPage.70");installText.Text=Lang.Get("InstallPage.InstallPage.71");};
            pictures.Unloaded+=(_,_)=>freshness.Stop();
            async Task CheckNow()
            {
                actionStatusSticky = true;
                ResetEvidence();
                flow.RequireClear(active);
                // Success may have arrived on this very page since it was opened.
                if (active != null && HasReceipt())
                {
                    installBatch = preferred;
                    await Visit(FirstInstallPreference.InstallTab);
                    return;
                }
                proceed.Children.Clear();
                if(!verified && flow.Runtime.Installed && !broken) await SelfCheck();
                if (broken) throw new InvalidDataException(Lang.Get("InstallPage.InstallPage.72"));
                clearProbeDisplay = ClearProbeDisplay;
                ((TextBlock)live.Child).Text = Lang.Get("InstallPage.InstallPage.73");
                if (!flow.Runtime.Installed)
                { ((TextBlock)live.Child).Text=Lang.Get("InstallPage.InstallPage.74"); throw new InvalidDataException(Lang.Get("InstallPage.InstallPage.75")); }
                try
                {
                    var result = await flow.Run("probe", s => installText.Text = Lang.Message(s), camera:active);
                    var check=ConnectionEvidence.Inspect(flow.CurrentProbe,result.TextOf("state"),ReadNodeService,result.TextOf("message"));
                    bool clear=!flow.Blocked(active);
                    connected = check.Ready && clear;
                    ((TextBlock)live.Child).Text=check.Status;
                    evidence.Text=$"{DateTime.Now:HH:mm:ss}   ·   {check.Evidence}";
                    bool stock=active!=null && profiles[active]=="4.00";
                    installText.Text=!stock?Lang.Get("InstallPage.InstallPage.76"):!clear?Lang.Get("InstallPage.InstallPage.77"):check.Status;
                    // Guard temporarily disables the parent, so IsEnabled reads false until it returns.
                    bool canPrepare = stock && clear && !ReviewFirst() && !flow.Interrupted &&
                        !flow.Blocked(active) && (check.Ready || check.Guide);
                    if (connected && stock && !canPrepare && !HasReceipt())
                    {
                        installText.Text = Lang.Get("InstallPage.Path.CheckAnswer");
                        proceed.Children.Add(ActionButton(Lang.Get("InstallPage.Path.Stock"), ShowStock));
                    }
                    // The old manual Zadig guide is replaced by one automatic two-stage preparation.
                    // Installation stays blocked until that preparation has passed on this connection.
                    install.IsEnabled = false;
                    install.Visibility = Visibility.Collapsed;
                    pictures.Children.Clear();
                    if (canPrepare)
                    {
                        installText.Text = Lang.Get("InstallPage.Driver.Needs0336");
                        pictures.Children.Add(Note(Lang.Get("InstallPage.Driver.Intro")));
                        pictures.Children.Add(Note(check.Guide ? Lang.Get("InstallPage.Driver.GuideReplaced")
                            : Lang.Get("InstallPage.Driver.Needs0336")));
                        pictures.Children.Add(ActionButton(Lang.Get("InstallPage.Driver.Prepare"), PrepareDrivers, true));
                        freshness.Start();
                    }
                }
                catch { ResetEvidence(); clearProbeDisplay=ClearProbeDisplay; ((TextBlock)live.Child).Text = Lang.Get("InstallPage.InstallPage.79"); installText.Text = Lang.Get("InstallPage.InstallPage.80"); throw; }
            }
            ResetEvidence();
            probe=ActionButton(Lang.Get("InstallPage.InstallPage.81"),CheckNow,true);
            probe.IsEnabled=pending==null;
            install.Content=Lang.Get("InstallPage.InstallPage.82");

            // One in-place refresh path for the top interruption card, the
            // connection/status controls and the bottom record list. It keeps
            // the user's scroll offset, task selection and expanded sections.
            void RefreshAll()
            {
                double offset = Scroller.VerticalOffset;
                string? oldFolder = pending?.Folder;
                bool hadPending = pending != null;
                RefreshPendingCard();
                bool pendingChanged = oldFolder != pending?.Folder || hadPending != (pending != null);
                // A prepare/check/install action result (including cancel/error
                // text) is sticky. Record refreshes must not replace it with a
                // generic "check connection" message; only the pending state's
                // own change may update that text.
                if (!actionStatusSticky && pendingChanged)
                {
                    ((TextBlock)live.Child).Text = pending == null
                        ? Lang.Get("InstallPage.InstallPage.44") : Lang.Get("InstallPage.InstallPage.45");
                    if (pending != null)
                        installText.Text = pending.Feedback != null ? Lang.Message(pending.Message)
                            : Lang.Get("InstallPage.InstallPage.46");
                    else if (!connected && !HasReceipt() && flow.LastInstall == null)
                        installText.Text = Lang.Get("InstallPage.InstallPage.43");
                }
                PaintSteps(verified, broken);
                probe.IsEnabled = pending == null;
                RefreshProgress();
                ShowTasks(tasks, flow, RefreshAll);
                DispatcherQueue.TryEnqueue(() => Scroller.ChangeView(null, offset, null, true));
            }
            var localRecord = Stack();
            if (pending == null && (active == null || profiles[active] != "4.00"))
            {
                if (profiles.Count == 0)
                    localRecord.Children.Add(ActionButton(Lang.Get("HistoryPage.HistoryPage.2"), async () =>
                    {
                        await ProfileEditor(null, stay: true);
                        if (active == null) return;
                        ResetEvidence();
                        installBatch = preferred;
                        await Visit(FirstInstallPreference.InstallTab);
                    }));
                else
                    localRecord.Children.Add(ActionButton(Lang.Get("InstallPage.CardGuide.3"), () => Visit(4)));
            }
            else localRecord.Visibility = Visibility.Collapsed;
            var connectionActions = Row(probe, install);
            var packageActions = Row(
                ActionButton(Lang.Get("InstallPage.InstallPage.119"), () => Visit(5)),
                ActionButton(Lang.Get("InstallPage.InstallPage.120"), () => Visit(4)),
                ActionButton(Lang.Get("InstallPage.InstallPage.121"), () => Visit(3)));
            reflowPage = () =>
            {
                HeaderLayout();
                packageActions.Orientation = TextScale > 1.5 ? Orientation.Vertical : Orientation.Horizontal;
                connectionActions.Orientation = TextScale > 1.5 ? Orientation.Vertical : Orientation.Horizontal;
            };
            reflowPage();
            if (showConnection)
            {
                setupPanel.Children.Add(Stack(Panel(LabelRow("\uE722", Lang.Get("InstallPage.InstallPage.2")), live), Note(Lang.Get("InstallPage.InstallPage.83") + (active ?? Lang.Get("InstallPage.InstallPage.84")) + Lang.Get("InstallPage.InstallPage.85")), localRecord, installText,evidence, proceed, connectionActions,pictures,
                new Expander { Header=Lang.Get("InstallPage.InstallPage.86"),HorizontalAlignment=HorizontalAlignment.Stretch,Content=
                Note(Lang.Get("InstallPage.InstallPage.87")) }));
                content.Children.Add(Card(setupPanel));
            }
            // Driver management is a dedicated top-level page (tab "驱动"), so it is
            // reachable from daily/update pages for prepared/upgraded users too.
            ShowTasks(tasks, flow, RefreshAll);
            content.Children.Add(tasks);
            if (flow.Blocked(active) && pending == null)
                content.Children.Add(Note(Lang.Get("InstallPage.InstallPage.91")));
            var records = Stack();
            var historyStatus = Tag(Lang.Get("InstallPage.InstallPage.92"));
            var countLabel = (TextBlock)historyStatus.Child;
            async Task Review(string directory)
            {
                records.Children.Clear();
                countLabel.Text = Lang.Get("InstallPage.InstallPage.93");
                var picker = new ComboBox { HorizontalAlignment = HorizontalAlignment.Stretch };
                var message = Note("");
                try
                {
                    var data = await setup.List(directory);
                    string[] ids = data.GetProperty("jobs").EnumerateArray().Select(x => x.GetString()!).ToArray();
                    int total = data.GetProperty("total").GetInt32();
                    if (ids.Length == 0)
                    {
                        countLabel.Text = Lang.Get("InstallPage.InstallPage.94");
                        records.Children.Add(Note(Lang.Get("InstallPage.InstallPage.95")));
                        return;
                    }
                    countLabel.Text = Lang.F("InstallPage.InstallPage.96", total) + (total > ids.Length ? Lang.Get("InstallPage.InstallPage.97") : "");
                    picker.ItemsSource = ids.Select((id, i) =>
                        $"{id[..4]}-{id[4..6]}-{id[6..8]}   {id[9..11]}:{id[11..13]}:{id[13..15]}     ·     " +
                        (id.EndsWith("-backup") ? Lang.Get("InstallPage.InstallPage.98") : Lang.Get("InstallPage.InstallPage.99")) + (i == 0 ? Lang.Get("InstallPage.InstallPage.100") : "")).ToArray();
                    picker.SelectedIndex = 0;
                    async Task ReadItem()
                    {
                        string id = ids[picker.SelectedIndex];
                        message.Text = Lang.Get("InstallPage.InstallPage.101");
                        try
                        {
                            var record = await setup.Check(directory, id);
                            if (record.TextOf("id") != id) throw new InvalidDataException(Lang.Get("InstallPage.InstallPage.102"));
                            message.Text = (record.GetProperty("latest").GetBoolean() ? "" : Lang.Get("InstallPage.InstallPage.103")) +
                                (record.TextOf("state") switch
                                {
                                    "backup" => Lang.Get("InstallPage.InstallPage.104"),
                                    "modified-backup" => Lang.Get("InstallPage.InstallPage.105"),
                                    "report" => Lang.Get("InstallPage.InstallPage.106"),
                                    _ => Lang.Get("InstallPage.InstallPage.107")
                                });
                        }
                        catch (InvalidDataException e) { message.Text = Lang.Get("InstallPage.InstallPage.108") + Lang.Message(e.Message); }
                        catch { message.Text = Lang.Get("InstallPage.InstallPage.109"); throw; }
                    }
                    picker.SelectionChanged += async (_, _) =>
                    {
                        if (!busy && picker.SelectedIndex >= 0) await Guard(ReadItem);
                    };
                    records.Children.Add(Panel(picker, ActionButton(Lang.Get("InstallPage.InstallPage.110"), () => Review(directory))));
                    records.Children.Add(message);
                    await ReadItem();
                }
                catch { countLabel.Text = Lang.Get("InstallPage.InstallPage.59"); throw; }
            }
#if DEBUG
            if (PreviewDir != null) demoReview = Review;
#endif
            var pick = ActionButton(Lang.Get("InstallPage.InstallPage.111"), async () =>
            {
                if (await SelectFolder() is not string folder) return;
                LocalFolder(folder);
                await Review(folder);
            });
            var controls = Row(pick);
            var legacy = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "A7RVToolbox", "Studio", "v1.0", "A7R5-Studio");
#if DEBUG
            if (PreviewDir != null) legacy = Path.Combine(PreviewDir, "old");
#endif
            if (Directory.Exists(legacy)) controls.Children.Add(ActionButton(Lang.Get("InstallPage.InstallPage.112"), () => Review(legacy)));
            content.Children.Add(Card(Panel(LabelRow("\uE8B7", Lang.Get("InstallPage.InstallPage.113")), historyStatus),
                Note(Lang.Get("InstallPage.InstallPage.114")), controls, records, SetupDivider(),
                Panel(LabelRow("\uE8A5", Lang.Get("InstallPage.InstallPage.115")),
                    Tag(preferred == null ? Lang.Get("InstallPage.InstallPage.116") : Lang.Get("InstallPage.InstallPage.117") + preferred[..8])),
                Note(Lang.Get("InstallPage.InstallPage.118")), packageActions));
            // Local preparation only. Never probe a device or start a download on navigation.
            await Task.CompletedTask;
        }
        mode.SelectionChanged += async (_, _) =>
        {
            if (busy)
            {
                if (mode.SelectedIndex == 1) progress.Text = Lang.Get("InstallPage.Path.Confirmed");
                return;
            }
            await Guard(async () =>
            {
                RefreshProgress();
                content.Children.Clear();
                if (mode.SelectedIndex == 0) await Intro();
                else if (mode.SelectedIndex == 1) await Routine();
                else content.Children.Add(Card(TitleText(Lang.Get("InstallPage.InstallPage.122")),
                    Note(Lang.Get("InstallPage.InstallPage.123")),
                    Row(ActionButton(Lang.Get("InstallPage.InstallPage.124"), () => Visit(3), true), ActionButton(Lang.Get("InstallPage.InstallPage.125"), () => Visit(4)))));
            });
        };
        if (returning) await Routine();
        else await Intro();
    }

    private async Task CardGuide(StackPanel content, string? preferred)
    {
        if (active == null)
        {
            content.Children.Add(Card(TitleText(Lang.Get("InstallPage.CardGuide.1")),
                Note(Lang.Get("InstallPage.CardGuide.2")),
                Row(ActionButton(Lang.Get("Builder.5"), () => Visit(FirstInstallPreference.BuilderTab), true), ActionButton(Lang.Get("InstallPage.CardGuide.3"), () => Visit(4)))));
            return;
        }
        string camera = active;
        var flow = NewFlow();
        if (flow.Blocked(camera))
        {
            content.Children.Add(Card(TitleText(Lang.Get("InstallPage.CardGuide.4")),
                Note(Lang.Get("InstallPage.CardGuide.5")),
                Row(ActionButton(Lang.Get("InstallPage.InstallPage.124"), () => Visit(3)), ActionButton(Lang.Get("HelpPage.VerifyPage.1"), () => Visit(5)))));
            var tasks = Stack();
            ShowTasks(tasks, flow);
            content.Children.Add(tasks);
            return;
        }
        JsonElement history;
        try
        {
            history = await core.Call(["history", "--camera=" + camera]);
        }
        catch
        {
            content.Children.Clear();
            content.Children.Add(Card(TitleText(camera), Note(Lang.Get("InstallPage.Path.ReadError")),
                ActionButton(Lang.Get("InstallPage.Path.Retry"), async () =>
                {
                    if (active != camera) return;
                    content.Children.Clear();
                    await CardGuide(content, preferred);
                }, true),
                ActionButton(Lang.Get("InstallPage.CardGuide.7"), () => Visit(4))));
            throw;
        }
        string current = history.GetProperty("camera").TextOf("current");
        var all = history.GetProperty("packages").EnumerateArray().Reverse().ToArray();
        var rows = all.Where(i => i.TextOf("role") == "main" && i.TextOf("status") != "unchanged").ToArray();
        bool pending = all.Any(i => i.TextOf("status") == "installed" && string.CompareOrdinal(i.TextOf("version"), current) > 0);
        var profile = Stack(TitleText(Lang.F("InstallPage.CardGuide.6", camera, current)),
            ActionButton(Lang.Get("InstallPage.CardGuide.7"), () => Visit(4)),
            Note(Lang.Get("InstallPage.CardGuide.8")));
        content.Children.Add(Card(profile));
        if (rows.Length == 0)
        {
            content.Children.Add(Card(TitleText(Lang.Get("InstallPage.CardGuide.9")), Note(Lang.Get("InstallPage.CardGuide.10")),
                ActionButton(Lang.Get("InstallPage.CardGuide.11"), () => Visit(FirstInstallPreference.BuilderTab), true)));
            return;
        }
        int index = Array.FindIndex(rows, p => p.TextOf("batch") == preferred);
        string[] BatchLabels() => rows.Select(p => Lang.F("InstallPage.CardGuide.12",
            p.TextOf("version"), ContentLabel(p.TextOf("baseline")), Phase(p.TextOf("status")), p.TextOf("batch")[..8])).ToArray();
        var choose = new ComboBox {
            ItemsSource = BatchLabels(),
            HorizontalAlignment = HorizontalAlignment.Stretch, SelectedIndex = Math.Max(0, index) };
        var detail = Stack();
        content.Children.Add(Card(TitleText(Lang.Get("InstallPage.CardGuide.13")), choose, detail));
        var next = Stack();
        content.Children.Add(next);
        void ShowChoice()
        {
            detail.Children.Clear();
            next.Children.Clear();
            Notice.IsOpen = false;
            if (choose.SelectedIndex < 0) return;
            int slot = choose.SelectedIndex;
            var main = rows[slot];
            string target = main.TextOf("version"), batch = main.TextOf("batch");
            if (CardPrep.Problem(main, current, pending) is string message)
            {
                detail.Children.Add(Note(message));
                detail.Children.Add(Row(ActionButton(Lang.Get("Builder.5"), () => Visit(FirstInstallPreference.BuilderTab)), ActionButton(Lang.Get("Builder.2"), () => Visit(4)),
                    ActionButton(Lang.Get("Builder.Content.1"), () => Visit(3))));
                return;
            }
            try {LocalFolder(main.TextOf("folder"));CardPrep.Pair(main,all,camera);}
            catch(Exception ex){detail.Children.Add(Note(Lang.Get("InstallPage.CardGuide.14")+ex.Message));return;}
            string source = Path.Combine(main.TextOf("folder"), "main_" + target, "BODYDATA.DAT");
            detail.Children.Add(Note(Lang.F("InstallPage.CardGuide.15", target)));
            var status = Note(Lang.Get("InstallPage.CardGuide.16"));
            var readerTip = Note(Lang.Get("InstallPage.CardGuide.ReaderTip"));
            var actions = Stack();
            void ContinueOnCamera()
            {
                flow.RequireClear(camera);
                next.Children.Clear();
                next.Children.Add(Note(actions.Children.Count == 0 ? status.Text : Lang.Get("InstallPage.CardGuide.17")));
                next.Children.Add(Card(TitleText(Lang.F("InstallPage.CardGuide.18", current, target)),
                    Note(Lang.Get("InstallPage.CardGuide.19")),
                    Note(Lang.F("InstallPage.CardGuide.20", current, target)),
                    Note(Lang.Get("InstallPage.CardGuide.21")),
                    Row(ActionButton(Lang.Get("InstallPage.CardGuide.22"), () => Visit(3)), ActionButton(Lang.Get("InstallPage.CardGuide.23"), async () =>
                    {
                        var text = new TextBox { Header = Lang.Get("InstallPage.CardGuide.24"), MaxLength = 4, PlaceholderText = "4.xx" };
                        if (await Dialog(Lang.Get("InstallPage.CardGuide.25"), Stack(TitleText(camera), text, Note(Lang.Get("InstallPage.CardGuide.26"))), Lang.Get("InstallPage.CardGuide.27")) != ContentDialogResult.Primary) return;
                        if (text.Text != target) throw new InvalidDataException(Lang.Get("InstallPage.CardGuide.28"));
                        await core.Call(["record", "--camera=" + camera, "--role", "main", "--batch", batch, "--status", "confirmed"]);
                        await Reload(camera);
                        await Visit(4);
                        Tell(Lang.Get("InstallPage.CardGuide.29"), camera + "   ·   " + target, InfoBarSeverity.Success);
                    }))));
            }
            async Task CheckCard(bool allowCopy)
            {
                if (await SelectFolder() is not string root) return;
                string label = CardPrep.CheckDrive(root);uint serial=CardPrep.Volume(root);
                if (allowCopy && await Dialog(Lang.Get("InstallPage.CardGuide.30"), Stack(TitleText(label), Note(Lang.F("InstallPage.CardGuide.31", camera, current, target)),
                    Note(Lang.Get("InstallPage.CardGuide.32"))), Lang.Get("InstallPage.CardGuide.33")) != ContentDialogResult.Primary) return;
                try
                {
                    using var lease = flow.Reserve();
                    flow.RequireClear(camera);
                    var latest = await core.Call(["history", "--camera=" + camera]);
                    var packages = latest.GetProperty("packages").EnumerateArray().ToArray();
                    var live = packages.SingleOrDefault(p => p.TextOf("cam") == camera &&
                        p.TextOf("batch") == batch && p.TextOf("role") == "main");
                    if (latest.GetProperty("camera").TextOf("current") != current ||
                        live.ValueKind != JsonValueKind.Object || live.TextOf("version") != target ||
                        live.TextOf("folder") != main.TextOf("folder") || live.TextOf("sha256") != main.TextOf("sha256") ||
                        CardPrep.Problem(live, current, packages.Any(p => p.TextOf("status") == "installed" &&
                            string.CompareOrdinal(p.TextOf("version"), current) > 0)) != null)
                        throw new InvalidDataException(Lang.Get("InstallPage.CardGuide.34"));
                    LocalFolder(Path.GetDirectoryName(source)!);
                    status.Text = Lang.Get("InstallPage.CardGuide.35");
                    var verified = await core.Call(["verify", source, "--role", "main", "--version", target]);
                    CardPrep.Match(live, verified);
                    CardPrep.Pair(live, packages, camera);
                    flow.RequireClear(camera);
                    if (CardPrep.Volume(root)!=serial || CardPrep.CheckDrive(root) != label) throw new IOException(Lang.Get("InstallPage.CardGuide.36"));
                    status.Text = allowCopy ? Lang.Get("InstallPage.CardGuide.37") : Lang.Get("InstallPage.CardGuide.38");
                    bool wrote = await Task.Run(() => CardPrep.CopyOrVerify(source, root, main.TextOf("sha256"), allowCopy));
                    if(CardPrep.Volume(root)!=serial)throw new IOException(Lang.Get("InstallPage.CardGuide.39"));
                    // A second visit to the batch must recheck the files, not repeat the ledger transition.
                    if (live.TextOf("status") == "generated")
                    {
                        await core.Call(["record", "--camera=" + camera, "--role", "main", "--batch", batch, "--status", "copied"]);
                        var saved = await core.Call(["history", "--camera=" + camera]);
                        live = saved.GetProperty("packages").EnumerateArray().Single(p =>
                            p.TextOf("cam") == camera && p.TextOf("batch") == batch && p.TextOf("role") == "main");
                    }
                    if (live.TextOf("status") != "copied")
                        throw new InvalidDataException(Lang.Get("InstallPage.CardGuide.34"));
                    if (main.TextOf("status") != "copied")
                    {
                        rows[slot] = live;
                        choose.ItemsSource = BatchLabels();
                        choose.SelectedIndex = slot;
                    }
                    status.Text = (wrote ? Lang.Get("InstallPage.CardGuide.40") : Lang.Get("InstallPage.CardGuide.41")) + Lang.F("InstallPage.CardGuide.42", target);
                    actions.Children.Clear();
                    ContinueOnCamera();
                    Scroller.ChangeView(null, Scroller.ScrollableHeight, null, true);
                }
                catch
                {
                    status.Text = Lang.Get("InstallPage.CardGuide.43");
                    throw;
                }
            }
            actions.Children.Add(Row(ActionButton(Lang.Get("InstallPage.CardGuide.44"), () => CheckCard(true), true),
                ActionButton(Lang.Get("InstallPage.CardGuide.45"), () => CheckCard(false))));
            next.Children.Add(Card(TitleText(Lang.Get("InstallPage.CardGuide.46")), readerTip, status, actions));
            if (main.TextOf("status") == "generated")
                next.Children.Add(new Expander { Header = Lang.Get("InstallPage.CardGuide.47"), HorizontalAlignment = HorizontalAlignment.Stretch,
                    HorizontalContentAlignment = HorizontalAlignment.Stretch,
                    Content = Note(Lang.F("InstallPage.CardGuide.48", current, target)) });
            if (main.TextOf("status") == "copied")
                next.Children.Add(Card(TitleText(Lang.Get("InstallPage.CardGuide.49")), Note(Lang.Get("InstallPage.CardGuide.50")),
                    Row(ActionButton(Lang.Get("InstallPage.CardGuide.51"), () => { using var lease = flow.Reserve(); ContinueOnCamera(); return Task.CompletedTask; }),
                        ActionButton(Lang.Get("InstallPage.InstallPage.124"), () => Visit(3)))));
        }
        choose.SelectionChanged += (_, _) => { if (!busy) ShowChoice(); };
        ShowChoice();
    }
}
