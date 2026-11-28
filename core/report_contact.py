"""Where a bug report can go, and the command lines that hand it over.

Nothing here sends anything. The app saves the zip and opens the user's own
mail program (xdg-email, or a mailto: link) or browser; the user looks at it
and sends it, or does not.

REPORT_EMAIL is the one place the address is written. While it is empty the
interface shows no mail button.
"""
import urllib.parse

#: The address bug reports go to (a dedicated address for reports).
REPORT_EMAIL = "basecamplinux@gmail.com"
#: The issue the Makalu Max read-outs belong to.
ISSUE_URL = "https://github.com/ramisotti13-eng/BaseCamp-Linux/issues/115"

SUBJECT = "BaseCamp Linux bug report"
SUBJECT_MAKALU_MAX = "BaseCamp Linux: Makalu Max read-out (#115)"
BODY = ("Hello,\n\nthe bug report of BaseCamp Linux is attached (a ZIP file).\n\n"
        "What happened:\n\n")
BODY_MAKALU_MAX = ("Hello,\n\nthe read-out of my Makalu Max is attached (a ZIP file with "
                   "makalu-max-probe.txt in it), for issue #115.\n")


def address():
    """The address to send to, or "" when none is set."""
    return (REPORT_EMAIL or "").strip()


def mail_argv(zip_path, to, subject=SUBJECT, body=BODY):
    """xdg-email with the zip attached, as an argument list (no shell)."""
    return ["xdg-email", "--subject", subject, "--body", body, "--attach", zip_path, to]


def mailto_url(to, subject=SUBJECT, body=BODY):
    """A mailto: link with subject and body; files cannot go in one."""
    query = urllib.parse.urlencode({"subject": subject, "body": body},
                                   quote_via=urllib.parse.quote)
    return "mailto:%s?%s" % (urllib.parse.quote(to, safe="@"), query)
