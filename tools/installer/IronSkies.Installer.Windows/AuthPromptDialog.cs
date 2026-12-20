using System.Drawing;
using System.Runtime.Versioning;
using System.Windows.Forms;

namespace IronSkies.Installer.Windows;

[SupportedOSPlatform("windows")]
internal sealed class AuthPromptDialog : Form
{
    private readonly TextBox _tokenBox;

    public string? EnteredToken { get; private set; }

    public AuthPromptDialog(string repo, string detailMessage)
    {
        SuspendLayout();
        AutoScaleDimensions = new SizeF(96F, 96F);
        AutoScaleMode = AutoScaleMode.Dpi;
        Text = "GitHub Access Required — Iron Skies Setup";
        Size = new Size(520, 290);
        FormBorderStyle = FormBorderStyle.FixedDialog;
        StartPosition = FormStartPosition.CenterParent;
        MaximizeBox = false;
        MinimizeBox = false;
        BackColor = WizardTheme.BgWindow;
        ForeColor = WizardTheme.TextPrimary;

        var title = new Label
        {
            Text = "Sign in to download this release",
            Font = WizardTheme.HeadingFont(12.5f),
            ForeColor = WizardTheme.TextPrimary,
            Location = new Point(20, 18),
            AutoSize = true
        };

        var explanation = new Label
        {
            Text =
                $"The repository '{repo}' is currently private or requires authentication.\n\n" +
                "Paste a GitHub personal access token with read-only Contents access below " +
                "(kept in memory only — never saved to disk), or cancel and run `gh auth login` first.",
            Font = WizardTheme.BodyFont(9f),
            ForeColor = WizardTheme.TextMuted,
            Location = new Point(20, 52),
            Size = new Size(465, 76)
        };

        var tokenLabel = new Label
        {
            Text = "GitHub Personal Access Token:",
            Font = WizardTheme.SubheadingFont(9f),
            ForeColor = WizardTheme.TextPrimary,
            Location = new Point(20, 134),
            AutoSize = true
        };

        _tokenBox = new TextBox
        {
            Location = new Point(20, 158),
            Size = new Size(465, 28),
            BackColor = WizardTheme.BgInput,
            ForeColor = WizardTheme.TextPrimary,
            BorderStyle = BorderStyle.FixedSingle,
            UseSystemPasswordChar = true,
            Font = WizardTheme.MonoFont(9.5f)
        };

        var hintLabel = new Label
        {
            Text = detailMessage,
            Font = WizardTheme.BodyFont(8f),
            ForeColor = WizardTheme.StatusWarn,
            Location = new Point(20, 192),
            Size = new Size(465, 20),
            AutoEllipsis = true
        };

        var okBtn = WizardTheme.CreatePrimaryButton("Continue", 116, 34);
        okBtn.Location = new Point(369, 214);
        okBtn.Click += (_, _) =>
        {
            string val = _tokenBox.Text.Trim();
            if (string.IsNullOrWhiteSpace(val))
            {
                MessageBox.Show(this, "Please paste a GitHub token or click Cancel.", "Token required", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return;
            }
            EnteredToken = val;
            DialogResult = DialogResult.OK;
            Close();
        };

        var cancelBtn = WizardTheme.CreateSecondaryButton("Cancel", 96, 34);
        cancelBtn.Location = new Point(263, 214);
        cancelBtn.DialogResult = DialogResult.Cancel;

        AcceptButton = okBtn;
        CancelButton = cancelBtn;

        Controls.AddRange([title, explanation, tokenLabel, _tokenBox, hintLabel, okBtn, cancelBtn]);
        ResumeLayout(false);
        PerformLayout();
    }
}
