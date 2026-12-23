"""Transient WinForms content while the first WebView2 page loads."""


def show_startup(form) -> None:
    # pywebview has loaded the .NET assemblies and calls before_show on the UI thread.
    import System.Windows.Forms as forms
    from System.Drawing import Color, SystemColors
    from System.Globalization import CultureInfo

    panel = forms.TableLayoutPanel()
    panel.Dock = forms.DockStyle.Fill
    panel.BackColor = SystemColors.Window
    panel.ForeColor = SystemColors.WindowText
    if not forms.SystemInformation.HighContrast and form.is_dark_theme():
        panel.BackColor = Color.FromArgb(22, 24, 28)
        panel.ForeColor = Color.FromArgb(210, 216, 225)
    panel.ColumnCount = 1
    panel.RowCount = 2
    for _ in range(2):
        panel.RowStyles.Add(forms.RowStyle(forms.SizeType.Percent, 50.0))

    icon = forms.PictureBox()
    bitmap = form.Icon.ToBitmap()
    icon.Image = bitmap
    icon.Size = bitmap.Size
    icon.Anchor = forms.AnchorStyles.Bottom
    panel.Controls.Add(icon, 0, 0)
    message = forms.Label()
    message.AutoSize = True
    message.Anchor = forms.AnchorStyles.Top
    message.Margin = forms.Padding(0, 8, 0, 0)
    english = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "en"
    message.Text = "Loading eRechnung …" if english else "eRechnung wird geladen …"
    panel.Controls.Add(message, 0, 1)

    # Both events run on the UI thread. Also reveal error pages on failed loads.
    def dismiss(sender, _args):
        panel.Dispose()
        bitmap.Dispose()
        sender.NavigationCompleted -= dismiss
        sender.CoreWebView2InitializationCompleted -= initialized

    def initialized(sender, args):
        if not args.IsSuccess:
            dismiss(sender, args)

    form.webview.CoreWebView2InitializationCompleted += initialized
    form.webview.NavigationCompleted += dismiss
    form.Controls.Add(panel)
    panel.BringToFront()
