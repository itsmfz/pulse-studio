# Improving Pulse's music analysis

Pulse is not yet equivalent to Rekordbox. Its current analysis is an offline,
heuristic pipeline designed mainly for steady 4/4 MP3s. It checks a constant
beatgrid, estimates sections and keys, suggests up to eight Serato cue pads, and
withholds a plan when timing is unstable. Its vocal-overlap signal is a heuristic,
not a vocal stem or a verified vocal detector. Manual grid edits are currently a
local visual guide and do not regenerate phrases or transitions.

## What the research suggests

* Rekordbox documents separate BPM/grid, key, phrase and vocal analysis, and a
  cue system that can use examples of a DJ's own cue choices. Its phrase editor
  permits manual changes. These describe product capabilities, not the details
  of its proprietary algorithms. Sources: [product overview](https://rekordbox.com/en/feature/overview/),
  [phrase FAQ](https://rekordbox.com/en/support/faq/operation-hint/), and
  [cue analysis FAQ](https://rekordbox.com/en/support/faq/rekordbox7/).
* [Raveform](https://reference-global.com/article/10.5334/tismir.288) provides
  EDM-focused annotations for 1,423 tracks, including structural segments and
  beats; the paper describes ambiguity in gradual transitions and the need for
  manual beatgrid corrections. Check dataset and audio access terms before use.
* A [2024 ISMIR cue-point study](https://ismir2024program.ismir.net/poster_19.html)
  describes a model and a dataset of expert cue annotations. Its cue definitions
  and licensing must be checked against Pulse's pad roles before comparison.
* [MIREX structural segmentation](https://www.music-ir.org/mirex/wiki/2019%3AStructural_Segmentation)
  uses boundary precision and recall at 0.5 s and 3 s. Generic segment-boundary
  metrics do not by themselves measure whether a DJ's chosen hot cue is useful.
  [mir_eval](https://github.com/mir-evaluation/mir_eval/blob/main/mir_eval/beat.py)
  separately reports beat timing, commonly with a 70 ms tolerance. Neither
  automatically proves Serato compatibility or a good transition.

## A local cue benchmark

Create a reference JSON file with unique MP3 file names and the pads you have
actually reviewed. Values are cue positions in milliseconds. Set a pad to
`null` only when you listened and decided it should be empty. Leave a pad out
entirely when you haven't reviewed it. For example:

```json
[
  {"file": "example.mp3", "pads": {"1": 0, "3": null, "4": 96500, "6": null}}
]
```

Run the existing local analyzer without `--copies`, then evaluate its `plan.json`:

```powershell
python Pulse/pulse.py "D:\Music\Test folder" --out "D:\Pulse Benchmark"
python Pulse/benchmark.py references.json "D:\Pulse Benchmark\RUN\plan.json" --tolerance-ms 250
```

Replace `RUN` with the created timestamped directory. Analysis is read-only unless
`--copies` is explicitly passed. Results go to the selected output directory;
references and results may contain private track names and should stay local.
Use a single folder with unique filenames (or split the runs) because the
benchmark rejects duplicate names rather than guessing which track is meant.

The benchmark reports exact-pad matches, incorrect extra cues, missed cues,
misplaced cues, correctly empty pads, and tracks held for review. A misplaced
cue counts as both a false positive and false negative for precision and recall.
Held tracks and references missing from the plan are listed separately, not
silently counted as passes. The default 250 ms window is a tunable Pulse cue
criterion, not a claim of equivalence to a Rekordbox or MIREX score. Use the
per-track errors and listen to the disagreements; DJ cue placement is partly a
preference, and an absent BUILD 2 should not be labeled as a miss.

## Priorities

1. Assemble a diverse, reviewed local set of house, techno and tech-house tracks,
   including tracks without builds and tracks with gradual returns. Keep a
   separate holdout set before tuning thresholds. Measure by cue pad and genre,
   and include held-track rate and cue timing error.
2. Evaluate static and variable-tempo beatgrids and bar phase separately, then
   expose actionable low-confidence results. A beatgrid error propagates to
   phrasing and cue points.
3. Evaluate multiple possible boundaries and user corrections before attempting
   preference learning. Keep personalized settings local and avoid overwriting
   existing Serato markers or user edits.
4. Evaluate transitions by listening at matched level, including clashes and
   timing; a simple crossfade demo is not a model of a DJ's EQ decisions.

No benchmark against Rekordbox or published dataset has been run by adding this
tool. Comparable results require the same authorized audio, annotations and
evaluation procedure on both systems.
