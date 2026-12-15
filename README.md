<p align="center">
  <img src="docs/assets/banner.svg" width="100%" alt="Pulse Studio • Offline DJ prep for Windows">
</p>

<p align="center"><strong>Find the drop, hear the transition, then take the cues into Serato.</strong></p>

<p align="center">
  <a href="#quick-start">Quick start</a> &nbsp;·&nbsp;
  <a href="#hot-cues">Hot cues</a> &nbsp;·&nbsp;
  <a href="#transitions">Transitions</a> &nbsp;·&nbsp;
  <a href="#export-to-serato">Export to Serato</a> &nbsp;·&nbsp;
  <a href="#under-the-hood">Under the hood</a>
</p>

![Pulse cue editor with the first drop selected at 01:25.744 and seven active pads](docs/assets/editor.png)

Pulse Studio is a Windows desktop app for DJs who play house, techno and other steady 4/4 music. Drop in a folder of MP3s, review the suggested hot cues on each waveform and listen to how two tracks fit together. Analysis runs locally. **Your original files stay untouched.**

## Quick start

Use **Windows x64**, **Python 3.10** and **FFmpeg**. Check that `ffmpeg -version` works in PowerShell. The command-line executable is required even if another app already plays MP3s.

```powershell
git clone https://github.com/itsmfz/pulse-studio.git
cd pulse-studio
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe Pulse\studio.py
```

Choose **Add music** or drag a folder onto the library. Pulse scans subfolders in the background. Start with a few MP3s at least a minute long, ideally between 96 and 141 BPM.

## Hot cues

Each pad keeps the same job across tracks. In the screenshot above, Pulse found the first drop but couldn’t confirm a buildup before it. Pad 3 stays empty and the drop stays on pad 4.

| Pad | First half | Pad | Second half |
| --- | --- | --- | --- |
| <kbd>1</kbd> | **IN** · Start the mix | <kbd>5</kbd> | **BREAK** · Energy falls away |
| <kbd>2</kbd> | **BASS IN** · Low end arrives | <kbd>6</kbd> | **BUILD 2** · Second buildup |
| <kbd>3</kbd> | **BUILD 1** · First buildup | <kbd>7</kbd> | **DROP 2** · Groove returns |
| <kbd>4</kbd> | **DROP 1** · First payoff | <kbd>8</kbd> | **OUT** · Start mixing out |

Press <kbd>Space</kbd> to play or pause. Use <kbd>1</kbd> through <kbd>8</kbd> to jump to a cue. Scroll to zoom and drag a numbered flag to move it. Turn off **Snap to beat** for fine adjustments. To fill an empty pad, select it, seek and click **Set here**.

## Transitions

![Five suggested transitions showing key, tempo, phrase length and potential vocal overlap](docs/assets/transitions.png)

In the first match, start *Signal Bloom*’s exit at **04:17.174** and bring in *Night Ferry* at **00:34.918**. Both tracks are estimated at **9B**. A **+1.82%** adjustment brings the incoming track to **112 BPM** for an **8-bar** blend.

Choose **Preview** to hear the crossfade. Pulse considers 8, 16 and 32-bar phrases, screens for compatible keys and limits tempo changes to 3%. Orange warnings point to possible vocal clashes. Listen through the overlap, especially where lead synths might sound like vocals to the detector.

> Previews use the detected phrase boundaries. Editing a hot cue changes the export but does not recalculate the transition.

## Export to Serato

1. Choose **Export copies** for the selected track or all eligible tracks. Pulse creates a folder with tagged MP3s and a matching `plan.json`.
2. Load the copies in Serato DJ Pro and analyze them. Check the beatgrid and audition the cues.
3. For a timing report, choose **⋯ → Check analyzed copies** in Pulse and select the folder containing both the copies and the plan.

**Tracks on hold** include files with existing Serato markers, unsupported tags or unstable cue timing. Pulse leaves them out of the export. It never writes a beatgrid. Keep the plan with the copies if you want to check them later.

## Under the hood

| Stage | Implementation |
| --- | --- |
| [Beat and section analysis](Pulse/engine.py) | FFmpeg decodes mono audio at 16 kHz. NumPy tracks spectral changes every 8 ms and scores beat-aligned changes in energy. |
| [Phrase matching](Pulse/phrases.py) | Measured section boundaries define possible launch and exit windows. [Key estimates](Pulse/harmony.py) and [overlap checks](Pulse/blend.py) narrow the pairs. |
| [Timing check](Pulse/engine.py) | A second pass shifts the analysis origin by 184 ms. Missing or displaced pads beyond a 24 ms tolerance normally put the track on hold. |
| [MP3 export](Pulse/tags.py) | Pulse checks the source hash, writes a Serato Markers2 frame to a new copy and verifies the cue data, existing frames and audio bytes. |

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

The build uses the x64 .NET Framework 4.x C# compiler for the installer. It checks the extracted files against the bundle before writing `dist\Pulse-Setup-1.0.exe`. The installer is unsigned and requires a separate FFmpeg installation for analysis.

</details>

---

Screenshots use fictional track names and artwork. Pulse Studio is an independent project by [@itsmfz](https://github.com/itsmfz). Serato does not sponsor or endorse it. Thanks to the [serato-tags documentation](https://github.com/Holzhaus/serato-tags/tree/main/docs) for the metadata format notes.
