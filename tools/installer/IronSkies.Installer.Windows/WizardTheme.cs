using System.Drawing;
using System.Runtime.Versioning;
using System.Windows.Forms;

namespace IronSkies.Installer.Windows;

[SupportedOSPlatform("windows")]
internal static class WizardTheme
{
    public static readonly Color BgWindow = Color.FromArgb(20, 27, 36);
    public static readonly Color BgHeader = Color.FromArgb(14, 19, 26);
    public static readonly Color BgCard = Color.FromArgb(29, 39, 51);
    public static readonly Color BgCardSelected = Color.FromArgb(37, 52, 70);
    public static readonly Color BgInput = Color.FromArgb(18, 24, 32);
    public static readonly Color BorderSubtle = Color.FromArgb(52, 67, 85);
    public static readonly Color AccentBrass = Color.FromArgb(216, 154, 60);
    public static readonly Color AccentBrassHover = Color.FromArgb(232, 173, 79);
    public static readonly Color TextPrimary = Color.FromArgb(240, 244, 248);
    public static readonly Color TextMuted = Color.FromArgb(164, 178, 196);
    public static readonly Color StatusOk = Color.FromArgb(110, 204, 134);
    public static readonly Color StatusWarn = Color.FromArgb(235, 180, 74);
    public static readonly Color StatusError = Color.FromArgb(235, 106, 106);

    public static Font HeadingFont(float size = 15f) => new("Segoe UI", size, FontStyle.Bold);
    public static Font SubheadingFont(float size = 10.5f) => new("Segoe UI", size, FontStyle.Bold);
    public static Font BodyFont(float size = 9.5f) => new("Segoe UI", size, FontStyle.Regular);
    public static Font MonoFont(float size = 8.5f) => new("Consolas", size, FontStyle.Regular);

    public static Button CreatePrimaryButton(string text, int width = 132, int height = 36)
    {
        var btn = new Button
        {
            Text = text,
            Width = width,
            Height = height,
            FlatStyle = FlatStyle.Flat,
            BackColor = AccentBrass,
            ForeColor = Color.FromArgb(18, 22, 28),
            Font = new Font("Segoe UI", 9.5f, FontStyle.Bold),
            Cursor = Cursors.Hand
        };
        btn.FlatAppearance.BorderSize = 0;
        btn.FlatAppearance.MouseOverBackColor = AccentBrassHover;
        return btn;
    }

    public static Button CreateSecondaryButton(string text, int width = 112, int height = 36)
    {
        var btn = new Button
        {
            Text = text,
            Width = width,
            Height = height,
            FlatStyle = FlatStyle.Flat,
            BackColor = BgCard,
            ForeColor = TextPrimary,
            Font = BodyFont(9.5f),
            Cursor = Cursors.Hand
        };
        btn.FlatAppearance.BorderColor = BorderSubtle;
        btn.FlatAppearance.BorderSize = 1;
        btn.FlatAppearance.MouseOverBackColor = BgCardSelected;
        return btn;
    }

    public static Button CreateDangerButton(string text, int width = 132, int height = 36)
    {
        var btn = CreatePrimaryButton(text, width, height);
        btn.BackColor = Color.FromArgb(190, 62, 62);
        btn.ForeColor = TextPrimary;
        btn.FlatAppearance.MouseOverBackColor = Color.FromArgb(212, 78, 78);
        return btn;
    }

    public static Panel CreateCardPanel(int x, int y, int width, int height)
    {
        return new Panel
        {
            Location = new Point(x, y),
            Size = new Size(width, height),
            BackColor = BgCard,
            BorderStyle = BorderStyle.FixedSingle
        };
    }

    public static Icon? LoadAppIcon()
    {
        try
        {
            using var s = WindowsIntegration.OpenEmbeddedIconStream();
            return s is null ? null : new Icon(s);
        }
        catch
        {
            return null;
        }
    }

    public static Image? LoadAppLogo()
    {
        try
        {
            using var s = WindowsIntegration.OpenEmbeddedLogoStream();
            if (s is null)
                return null;
            using var raw = Image.FromStream(s);
            return new Bitmap(raw);
        }
        catch
        {
            return null;
        }
    }
}
