# Idiograph

Idiograph is free, open-source software for Interpretative Phenomenological Analysis (IPA) and
reflexive thematic analysis (RTA). Analyse interviews offline on Mac, Windows or Linux.

> ⚠️ **Early preview.** Your data could be damaged or lost. Keep backups and try the demos first.
> Send feedback by email or with the bug button.

**[Download Idiograph](https://idiograph.app/download)** · [Installation instructions](#which-file-do-i-need) · [Watch the IPA film (66 seconds)](https://idiograph.app/#film-box)

**Try it first.** On Home, open *Living with a dog* (IPA). Read a passage beside its experiential
statement, then find that statement on the PETs board. Open the RTA demo to compare the same interview.

[![Watch the IPA film showing the journey from transcript to theme](docs/images/film-preview.webp)](https://idiograph.app/#film-box)

[Read the film in five steps](https://idiograph.app/#film-guide)

## Choose a method

- **IPA** starts with experiential statements, quotes and notes beside the transcript. Group statements
  into personal experiential themes (PETs), then compare across interviews in group experiential themes (GETs).
- **Longitudinal IPA** adds PETs at each timepoint, LPETs, LGETs and Trajectories.
- **Reflexive thematic analysis** follows Braun and Clarke. Its screens are Coding, the Code list and Themes.

<details>
<summary>Follow the IPA demo in three screenshots</summary>

The fictional interviews and analysis were made with AI. These pictures illustrate the software.

![Experiential statements beside the transcript](docs/images/statements.webp)

![A personal experiential theme on the canvas](docs/images/pets.webp)

![Group experiential themes across participants](docs/images/gets.webp)

</details>

## Three principles

1. **Human first.** You decide which suggestions to keep, change or ignore.
2. **Your files, your machine.** Work offline in Excel workbooks your supervisor can read. No account or subscription required.
3. **Flexible.** Project settings let you adapt the method’s defaults.

## Which file do I need?

| Your computer | The file |
| --- | --- |
| Mac with Apple Silicon (M1 or later) | [Idiograph.dmg](https://github.com/Pharkie/idiograph/releases/latest/download/Idiograph.dmg) |
| Windows | [Idiograph-Setup.exe](https://github.com/Pharkie/idiograph/releases/latest/download/Idiograph-Setup.exe) |
| Ubuntu, Debian or Mint (x86-64, manual updates) | [Idiograph-amd64.deb](https://github.com/Pharkie/idiograph/releases/latest/download/Idiograph-amd64.deb) |
| Linux AppImage (x86-64, self-updating) | [Idiograph-x86_64.AppImage](https://github.com/Pharkie/idiograph/releases/latest/download/Idiograph-x86_64.AppImage) |

Each link gets the latest release.

### Mac

Open `Idiograph.dmg` and drag Idiograph to Applications. macOS says it cannot check the unsigned app. Open it from System Settings, Privacy and Security, Open Anyway. You only do this once.

### Windows

Run `Idiograph-Setup.exe`. Windows says it protected your PC, because the installer is unsigned. Click
More info, then Run anyway. You only do this once.

### Linux

Make `Idiograph-x86_64.AppImage` executable and run it. It updates itself. Ubuntu 24.04 needs `libfuse2t64` for that.
Ubuntu, Debian and Mint can install `Idiograph-amd64.deb` instead, which does not update itself.

### From source

To work on the app, clone it and install Python 3.11 or later. Then double-click `run.command` on a
Mac or `run.bat` on Windows, or run `./run.sh` on Linux. On Windows, tick "Add python.exe to PATH".

## First run

Four demo projects let you try the app. Their interviews are invented and were made with AI. They are
Living with a dog (IPA and RTA), First year on an allotment (longitudinal IPA) and Working from home
(RTA). Reset demo puts each one back as it was.

A project is a folder of participants' folders. Open project opens one you have. New project
sets one up with its folder, name, question and method, then you add transcripts on its page.

## Your transcript

A participant's folder holds an Excel workbook with three columns, Name, Timestamp and Transcript, and
one passage per row, as in `template/Transcript template.xlsx`. If a VTT, SRT, text, Word, CSV or Excel
file is in its `Source` folder, Idiograph offers to "make a workbook" from it.

## AI

AI suggestions are off by default. Use your own provider key or run a model locally with Ollama or LM Studio.
[Agent access](docs/agents.md) through the command line or Claude Desktop needs separate project permission.

## Privacy

You can analyse interviews offline. Here’s what leaves your computer when you use connected features.

| Feature | What goes where |
| --- | --- |
| AI suggestions | A local model processes prompts on your computer. A remote provider receives the prompt and relevant project material. |
| Agent access | The agent can send everything it reads to its provider, including whole interviews. |
| Working together | Teammates receive encrypted project updates and, if selected, recordings through a shared folder or relay. The relay sees connection and transfer details. |
| Relay approval | The operator can read your name, institution, email and purpose. Leave participant details out. |
| Update checks | When enabled, automatic checks give GitHub your internet address and app version. |
| Demo downloads | GitHub receives your request for recordings. |
| Check key or list models | The chosen provider receives your key. |
| Email updates | If you subscribe, Idiograph stores your address and signup details. |

When you press Send, Idiograph sends the author your feedback note and any reply address you give,
along with the app's version, your system, the screen it came from and the time. No project files are
attached. Leave participant details out of your note.

See the [manual](docs/manual.md#what-leaves-your-computer) and [privacy notice](https://idiograph.app/privacy).

## Contributing

Pull requests are welcome under the same licence. GitHub runs the suite on each, as does
`.venv/bin/python tests/test_idiograph.py --train`.

The [manual](docs/manual.md) is for when you are stuck. The [internals](docs/internals.md) say how it runs.

## Licence and support

Idiograph's licence is the GNU Affero General Public License version 3. It is in `LICENSE`. Two terms of its
section 7 and the third-party software are in `NOTICE.md`. The demo's recordings are the one exception.
They are AI voices made with Google Gemini. Their licence is in `packaging/recording/LICENSE-audio.md`.
Pictures: Open Peeps (Pablo Stanley), Notionists (Zoish), Shapes (DiceBear).
If it helps your work, please consider buying me a coffee. A GitHub star also helps others find it.

<a href='https://ko-fi.com/X8X01NIXRB' target='_blank'><img height='36' style='border:0px;height:36px;' src='https://storage.ko-fi.com/cdn/kofi6.png?v=6' border='0' alt='Buy Me a Coffee at ko-fi.com' /></a>
