# Pulse Studio 2.1 beta readiness

**Decision** — Hold commercial release. The test build is for local evaluation.

| Area | Evidence | Still open |
| --- | --- | --- |
| Processing | 50 distinct MP3 hashes from a local backup folder, two workers, 155.3 s. 48 ready, one protected by existing markers, one uncertain grid, zero decoder failures. | No independent accuracy labels on this run. |
| Scoring | Synthetic 1,000-track test verifies a known distribution of misses and timing errors. | Independently annotate 500–1,000 distinct tracks across target genres. |
| Beta sessions | Offline review and feedback downloads tested in Edge. | Recruit 10–20 working DJs when outreach resumes. No invitations sent. |
| Library | Edge ingested 10,000 synthetic rows, paged and found the last title in 273 ms in one run. | Full imports, startup memory, transitions and long sessions with real artwork and audio need separate testing. |
| Serato DJ Pro 4.0.5 | One 80-second 120 BPM click fixture. Eight named and colored pads visible. All eight timestamps survived analysis at 2, 10, 18, 26, 34, 42, 50 and 66 s. | Detected grid origin was 45.96 ms after zero. Check additional encoders and versions before changing timing. |
| rekordbox 7.3.0 | Local XML and M3U8 parsing tests verified paths, ordering and XML pad names and times. | In-app XML import unverified. Window activation and click timed out after startup. |
| Signing | Build supports SignTool for the app, window host and installer, plus signature verification and a separate SHA-256 checksum. | No certificate was available. Require a trusted signing identity for distribution. |

## Review design

Collect independent decisions before showing detector output. Start with five tracks per DJ for the usability trial. A separate labeling project can reach 500 distinct tracks with 20 DJs each covering 25 different tracks. Include house, techno, fast EDM, tracks with ambiguous boundaries and absent builds. Assign a shared subset to two reviewers for disagreement analysis in addition to the distinct-track quota. Resolve disagreements before scoring. Keep alternate encodings and edits of a recording together and deduplicate before creating a final manifest. A file hash alone cannot identify different masters.

Use the same audio bytes for the review and prediction. Keep the plan frozen before any cue edits or writes. Run the CLI against a reviewed JSON and its matching plan. Run separate comparisons at 50 and 250 ms. Record missing, held and partially reviewed tracks alongside precision, recall, median and 95th percentile absolute timing errors. Timing errors include misplaced predictions where both sides have a time. Empty pads count separately. A held track contributes no pad outcomes. Review accuracy by pad and genre.

The first eight hexadecimal digits of each SHA-256 identifier modulo five assign about one fifth of files to holdout when the remainder is zero. Freeze assignments before tuning. Separate the holdout reviews and withhold those scores from detector development. Filename-only reviews remain unsplit. The summary counts all eight explicit judgments as complete, including confirmed absences. Check that the number of reviewed positive examples is adequate for each pad. Agree on minimum acceptable precision, recall, held rate and live-use risk with testers before looking at final holdout results.

## Distribution checks

Set PULSE_REQUIRE_SIGNING=1 and PULSE_SIGNING_THUMBPRINT to the signing certificate thumbprint when building for distribution. SignTool must be on PATH. Run a fresh build and verify signatures, extraction and installation on a clean Windows account. Retest restore, offline launch, missing FFmpeg and external DJ imports. Resolve any data-loss issue before expanding the beta. Keep local plans, reports, tester identifiers and music out of the release package.
