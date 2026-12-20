<p align="center">
  <img src="docs/assets/banner.svg" width="100%" alt="Pulse Studio • Offline DJ prep for Windows">
</p>

<p align="center"><strong>Find the drop, hear the transition, then take the cues into Serato.</strong></p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#hot-cues">Hot cues</a> ·
  <a href="#transitions">Transitions</a> ·
  <a href="#export-to-serato">Export</a> ·
  <a href="#under-the-hood">How it works</a>
</p>

![Pulse cue editor with the first drop selected at 01:25.744 and seven active pads](docs/assets/editor.png)

Pulse Studio is a Windows desktop app for DJs who play house, techno and other steady 4/4 music. Drop in a folder of MP3s, review the suggested hot cues on each waveform and listen to how two tracks fit together. Analysis runs locally. When you choose **Save cues**, Pulse backs up the MP3 before writing its cue metadata.

## Quick start

Use **Windows x64**, **Python 3.10**, **Node.js 22.12+**, **Microsoft Edge WebView2 Runtime** and **FFmpeg**. The desktop window uses the .NET Framework 4.x compiler. Check that `ffmpeg -version` works in PowerShell. The command-line executable is required even if another app already plays MP3s.

```powershell
git clone https://github.com/itsmfz/pulse-studio.git
cd pulse-studio
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm --prefix ui ci
.\ui\build-host.ps1
npm --prefix ui run build
.\.venv\Scripts\python.exe Pulse\desktop.py
```

Choose **Add music** or drag a folder onto the library. Pulse scans subfolders in the background. Start with a few MP3s at least a minute long. The detector checks house tempos and considers faster tempos up to 190 BPM when the rhythmic evidence is stronger. Tempo and cue positions still need listening checks.

### Crates and review

Create a crate in the library with the plus button. Use a track's options menu to add or remove it from a crate. Crates are local Pulse playlists, and do not alter or sync Serato crates. Rename or delete them from the crate list.

The Review filter gathers tracks with warnings. You can place and move cues while reviewing, adjust the local beatgrid guide, and preview one, two or four bars around a cue. Those edits stay in the local review plan while warnings remain, and the track is skipped during export. Use a track's options menu to reanalyze it with the current detector. Tracks with existing edits are protected from reanalysis. Grid edits in Pulse do not change the grid in Serato.

When a stable audio grid disagrees with the Serato grid, Pulse may show audio-only cue suggestions for listening in Review. These are provisional: they do not change the Serato grid and cannot be saved while the conflict remains. Check the downbeat and timing in Serato before relying on them.

After an import, **Import report** lists tracks that are ready, need review, were skipped or were stopped. Open a reviewed track directly or retry skipped and stopped files. The report is stored locally with the Pulse session and includes the original file paths. A new import replaces the previous report. If Pulse closes during an import, unfinished tracks appear as stopped when it next opens.

Use **To save**, **Saved**, and **Review** to navigate the preparation queue. **Next to save** opens the next eligible track; it does not save automatically. Saved means the current cues were written by this Pulse session, not that Serato has verified them.

If a drive is disconnected or a source file changes, Pulse keeps the previous session entry and cue edits instead of replacing them. Reconnect or restore the original file and reopen Pulse to bring it back. A changed source cannot be reimported over its protected session entry.

### Desktop interface

Pulse 1.3 uses [shadcn/ui](https://ui.shadcn.com/), React and Tailwind for the library, transport, pads and transition workspace. The [Windows host](Pulse/Window.cs) loads the bundled interface locally. It exchanges messages with the [Python controller](Pulse/desktop.py) over standard input and output. Playback, analysis and export stay on your PC.

After a UI change, run `npm --prefix ui run build` again. The previous Qt interface remains available through `Pulse/studio.py`. Both source launchers use the same session, so close one before opening the other.

## Hot cues

Each pad keeps the same job across tracks. In the screenshot above, Pulse found the first drop but couldn’t confirm a buildup before it. Pad 3 stays empty and the drop stays on pad 4.

| Pad | Cue | Pad | Cue |
| --- | --- | --- | --- |
| <kbd>1</kbd> | **IN** · Start the mix | <kbd>5</kbd> | **BREAK** · Energy falls away |
| <kbd>2</kbd> | **BASS IN** · Low end arrives | <kbd>6</kbd> | **BUILD 2** · Second buildup |
| <kbd>3</kbd> | **BUILD 1** · First buildup | <kbd>7</kbd> | **DROP 2** · Groove returns |
| <kbd>4</kbd> | **DROP 1** · First payoff | <kbd>8</kbd> | **OUT** · Start mixing out |

Press <kbd>Space</kbd> to play or pause. Use <kbd>1</kbd> through <kbd>8</kbd> to jump to a cue. Scroll to zoom and drag a numbered flag to move it. Turn off **Snap to beat** for fine adjustments. To fill an empty pad, select it, seek and click **Set here**. Choose **Edit grid** to tap a tempo, position the guide at the playhead, nudge it by a beat and preview it on the waveform. Press **Preview cue** to audition the selected point. Choose one, two or four bars on each side.

## Transitions

![Five suggested transitions showing key, tempo, phrase length and potential vocal overlap](docs/assets/transitions.png)

In the first match, start *Signal Bloom*’s exit at **04:17.174** and bring in *Night Ferry* at **00:34.918**. Both tracks are estimated at **9B**. A **+1.82%** adjustment brings the incoming track to **112 BPM** for an **8-bar** blend.

Choose **Preview** to hear a locally rendered crossfade and open **How to mix this pair** for deck positions, tempo and the start and end of the handoff. The demo shows its current stage as it plays; it models volume fades, not EQ or controller movements. Pulse considers 8, 16 and 32-bar phrases, screens for compatible keys and limits tempo changes to 3%. Orange warnings point to possible vocal clashes. Listen through the overlap, especially where lead synths might sound like vocals to the detector.

The transition view shows up to three ranked incoming songs per outgoing song and can filter to the currently selected outgoing track. Existing Serato markers alone do not block read-only transition previews when the rest of the analysis is usable; those markers still block cue saving. A grid or timing warning still excludes the track from recommendations.

> Previews use the detected phrase boundaries. Editing a hot cue changes the export but does not recalculate the transition.

## Export to Serato

1. Select a track, check the waveform and audition its cues.
2. Choose **Save cues** or press <kbd>Ctrl</kbd> + <kbd>S</kbd>. Pulse makes a verified backup in the track's `Pulse Backups` folder before writing cues into the original MP3.
3. Load the song in Serato DJ Pro and check the beatgrid and cue placement. If Serato has the file open and blocks the save, close the track and try again.

Tracks on hold are not saved. Existing Serato markers are protected unless they exactly match a marker block that this Pulse session previously wrote. This protects existing cues and unsupported markers. A manually adjusted grid is a local guide. Pulse does not write it into Serato.

For supported `Serato Markers2` data with no competing legacy marker block, Pulse can show existing hot cues in a separate read-only panel after analysis. Other marker formats remain protected and may not be displayed. This panel does not merge or write cues; the hot-cue pads still show Pulse's separate suggestions.

To export copies instead, use **More options → Export selected copy** or **Export eligible copies**. For a timing report after Serato analyzes exported copies, use **More options → Check analyzed copies** with their `plan.json`.

## Under the hood

| Stage | Implementation |
| --- | --- |
| [Beat and section analysis](Pulse/engine.py) | FFmpeg decodes mono audio at 16 kHz. NumPy tracks spectral changes every 8 ms and scores beat-aligned changes in energy. |
| [Phrase matching](Pulse/phrases.py) | Measured section boundaries define possible launch and exit windows. [Key estimates](Pulse/harmony.py) and [overlap checks](Pulse/blend.py) narrow the pairs. |
| [Timing check](Pulse/engine.py) | A second pass shifts the analysis origin by 184 ms. Missing or displaced pads beyond a 24 ms tolerance normally put the track on hold. |
| [MP3 save](Pulse/tags.py) | Pulse verifies a backup and source hash, writes a Serato Markers2 frame to a temporary file, checks preserved frames and audio, then replaces the original. |

<details>
<summary><strong>Batch analysis from PowerShell</strong></summary>

From the repository root, run a preview with your own music folder.

```powershell
.\.venv\Scripts\python.exe Pulse\pulse.py "C:\Music\House" --recursive --auditions
```

Open `Pulse-Blend-Guide.html` in the new folder under `Music\Pulse Previews`. The run also produces JSON plans and CSV reports. Omit `--auditions` to skip WAV rendering. Add `--copies` to export eligible MP3s.

</details>

<details>
<summary><strong>Tests and local Windows build</strong></summary>

```powershell
.\.venv\Scripts\python.exe Pulse\tests.py
.\.venv\Scripts\python.exe -m pip install pyinstaller==6.19.0
.\.venv\Scripts\python.exe build.py
```

The tests use synthetic inputs and temporary files. They cover cue selection, phrase boundaries, key matching, transition scoring and metadata round trips. They do not measure accuracy on a particular music collection.

The build uses the x64 .NET Framework 4.x C# compiler for the installer. It checks the extracted files against the bundle before writing `dist\Pulse-Setup-1.3.exe`. The installer is unsigned and requires a separate FFmpeg installation for analysis.

</details>

---

Screenshots use fictional track names and artwork. Pulse Studio is an independent project by [@itsmfz](https://github.com/itsmfz). Serato does not sponsor or endorse it. Thanks to the [serato-tags documentation](https://github.com/Holzhaus/serato-tags/tree/main/docs) for the metadata format notes.
