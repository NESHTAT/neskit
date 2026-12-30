# What's new

[Русский](ru/news.md)

## 30 December 2026 · Neskit 0.1.0a79 { #a79 }

**Start a Python project from the keyboard.** Accept the suggested name
with Enter, then press Enter on **Start**. The counter now has a **Reset**
button. [Try a template](workspace.md#starters).

## 30 December 2026 · Neskit 0.1.0a78 { #a78 }

**Check a backup before moving it.** Run `neskit check-backup orders.nkbackup`
to check designs and SQLite records without creating a project. Add `--json`
for a summary without record contents. [Recovery guide](workspace.md#backup).

## 30 December 2026 · Neskit 0.1.0a77 { #a77 }

**Find the apps you use most.** Star a project in Workspace, select
[Favorites](workspace.md#favorites) and choose **Running** to see which
of your favorites are live. Stars survive a Workspace restart.

## 30 December 2026 · Neskit 0.1.0a76 { #a76 }

**Pick up where you left off.** Select [Recent](workspace.md#recent) to see
the last five projects you launched or opened in Builder. Reopening a project
moves it to the top without adding a duplicate. Failed launches do not count.

## 24 December 2026 · Neskit 0.1.0a75 { #a75 }

**Save your project and go straight to its card.** Builder shows naming rules
before you save. If `books` already exists, the message stays beside the input
so you can change it to `books-2`. Once saved, [Workspace](workspace.md)
focuses **Start** on the new card. Press Enter when you're ready to run it.

## 23 December 2026 · Neskit 0.1.0a74 { #a74 }

**Try the counter without searching for it on a small screen.**
In [your first app](quickstart.md), choose **Go to counter**. The preview
scrolls into view and focuses **Increment**. Press Enter to count a page.
Choose **Back to steps**, then **View Python** to reopen the code panel
and see how the app works. These shortcuts are specific to the guided editor.

## 21 December 2026 · Neskit 0.1.0a73 { #a73 }

**Ask a follow-up question only when it matters.** Add a “Reply requested”
switch to a feedback form. When someone turns it on, ask for an email
address. Turn it off again and the address stays in the form, but Neskit
skips it during validation and leaves it out of the submission.

In Builder, use **Show if** to control visibility or **Require if** to keep
a field visible and make it mandatory for particular answers. Both rules
are exported to Python. [Build the example](builder.md#conditional-fields).

### Forms and data · a70–a72

- [Build a form](builder.md#visual-forms) with up to eight fields.
  Add a dropdown, date, checkbox, switch or multiline note.
- [Save records to SQLite](builder.md#form-records) by mapping fields to
  columns. The canvas uses test records, separate from the running app.
  SQLite forms still require every column and do not support conditions.

### Try the preview

[Start Workspace](quickstart.md) and build a reading tracker. Save it,
run it from its project card and open the generated `app.py` in your editor.
The app needs the Neskit package, but not Builder.

The a73 GitHub preview is source only, without wheel or sdist packages.
Use it on a trusted local machine. It is not a PyPI release or
Public Alpha. Older drafts still open. Back up your project before saving
in `neskit/37`, which requires a73 or later.
[See the roadmap](roadmap.md#first-run) · [GitHub releases](https://github.com/NESHTAT/neskit/releases)
