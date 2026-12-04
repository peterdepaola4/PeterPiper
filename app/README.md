# PeterPiper

Click-to-draw (plus 'auto-select the obvious ones') ROI tracking for Nikon .nd2
fluorescence time series. See `READ ME.txt` next to `PeterPiper.bat` for how to use it.

Install: `PeterPiper.bat` (Mac: `PeterPiper.command`) makes a private Python
environment in `%USERPROFILE%\.PeterPiper\venv` from the exact versions in
`requirements.txt` (fallback: `requirements-compatible.txt`). 4.4: one program folder
(`PeterPiper`) and one install for every version - PeterPiper updates itself in its folder
(`peterpiper/updater.py`, `peterpiper/updatefinish.py`), and when an update brings another
package list the launcher gets the changed packages into the same install at the next start
(its stamps `venv\installed_requirements*.txt` are copies of the lists the packages came
from). An install made by 4.3 or older is not used. What was really installed is
written to `venv\installed_versions.txt`. While pip runs, `install_progress.py` (standard
library only) adds a "still working" line whenever pip is quiet and checks the packages
one by one. After that everything runs locally (see `SECURITY.md`).

Code map (`peterpiper/`):
- `manual.py` - drawing an ROI at a click, auto-select, linking ROIs into cells,
  background, and the tracker (every ROI redrawn at every timepoint)
- `history.py` - remembers earlier runs of an .nd2 file (next to the data and in a
  per-computer index) so they can be loaded again
- `roifile.py` - saving / loading the ROI file and the session file (with the tracking)
- `provenance.py` - the settings and versions behind every number (for methods sections)
- `graphstyle.py` - how the graph looks (mean, error bars, symbols, titles, axes):
  the one place the mean / SEM / SD / 95% CI are computed
- `gui/clickwin.py` - the main window; `gui/setup.py` - the start window
- `gui/frames.py` - frames read in the background (smooth scrubbing / Play; V2.9: a
  half-size display copy of big frames, display only; V3.0: the frame you are on is
  read first, frames passed over are skipped, closing waits for a read in progress)
- `gui/theme.py` - the Midnight (dark) / Daylight (light) look of every window (V2.9)
- `users.py`, `gui/userdlg.py` - user profiles: each user's own folder (%USERPROFILE%\PeterPiper
  data, the same for every version) and results, only their own runs listed; rename / remove,
  export / import, runs found again on another computer (V2.9; the shared folder and
  portability V3.0)
- `syscheck.py`, `gui/syscheckdlg.py` - the computer check (long-path setting, Python) (V2.9)
- `gui/traces.py` - the trace panel (include / exclude, zoom, hover readout) and the
  live graph ('As exported' view: the look of the PNG graphs, 'Save this graph...')
- `gui/exportdlg.py`, `export.py` - the export list and the export itself, and the
  'Save this graph' dialog
- `gui/historydlg.py` - the 'analysed before' list of earlier runs
- `gui/imageview.py`, `gui/widgets.py`, `gui/workers.py` - the image, small controls
  (and the cell colours), background jobs
- `excel.py`, `plots.py`, `prism.py`, `prismfile.py` - Excel, PNG and Prism output (a
  .prism file is made from the Prism template with the data, titles and the live look)
- `prismstyle.py` - the look inside a .prism graph (error type, colours, lines, symbols,
  axes, fonts; every field checked in Prism 11) and reading a look back from a .prism
  ('Load look from a Prism file')
- `compare.py`, `gui/comparewin.py` - 'Compare runs': the mean of several saved, tracked
  runs in one graph (.prism with one data set per run, PNG / SVG, CSV)
- `rules.py` - the tracking rules: main channel + helper channels (V3.0), the older
  ONLY / WITH / AND / IF (applied exactly), helper image and 1 um guard
- `detectors.py`, `gui/traindlg.py` - trained auto-detect (V3.0): learns which cells you
  pick from your hand-analysed runs; scoreboard, quiz, saved buttons
- `measure.py`, `nd2io.py`, `config.py` - the measurements, reading the .nd2, settings
  (4.1: every value kept; cells below the 'x background' level at baseline are only
  flagged - `bg_flags`; the V3.0 ratio check no longer blanks anything)
- `segment.py`, `compartments.py` - the ROI object, image helpers, background region,
  mitochondria and whole-cell helpers used when you click
- `qc.py` - the quality checks that exclude a cell (with the reason shown)
- `safety.py` - file names, never-overwrite output files, and long Windows paths (every
  file is written and read with the extended-length form, so results deeper than 260
  characters still work)

PeterPiper 1.1 (see the manual, sections 6.14 - 6.18 and 8.13):
- `gui/setup.py` - the start screen (Analyse movies / Continue your queue / Compare,
  recent analyses, the queue); `gui/clickwin.py` - the analysis window (step pages,
  SAVE and EXPORT, the queue row, Smart auto-select)
- `batchqueue.py` - the movie queue; `userprefs.py` - small per-user JSON files;
  `events.py` - in-process events the optional parts listen to
- `smartselect.py` - Smart auto-select: bins, unlocking, learning (uses `detectors.py`)
- `users.py`, `profilesync.py`, `labshare.py`, `gui/userdlg.py` - merge profiles, keep
  in step through a folder, the lab folder, roles, optional password hashes
- `cloud.py`, `gui/storagedlg.py` - cloud / network folders, results location, back-ups
- `updater.py`, `gui/updatedlg.py` - Check for updates (on request); `updatecheck.py`: the once-a-day
  look for a new version at the start - the only network use
- `gui/theme.py`, `gui/colourvision.py`, `gui/widgets.py` - themes with their WCAG
  contrast check, colour-vision checks, the colour-blind-safe cell colours
- `achievements.py`, `gui/eggsdlg.py` - optional extras (they never touch data)

PeterPiper 1.2 (see the manual, sections 3.2, 3.8, 6.2, 6.4, 6.7 and 8.2):
- `absorb.py`, `gui/absorbdlg.py` - finding older PeterPiper versions on the computer and
  taking them in (what they kept copied into PeterPiper data, shortcuts re-pointed,
  program files and private Python moved to the Recycle Bin; the user's files stay)
- `roimerge.py` - the Merge tool: two ROIs next to each other (and their cells) joined
  into one by the smallest bridge, never on another cell's pixels
- `exportpaths.py`, `export.py`, `gui/exportdlg.py` - the export's 'Save in' folder, the
  planned path lengths (Excel 218, Explorer 259) and shorter names that fit
- `syscheck.py`, `gui/syscheckdlg.py` - 'Turn on Windows long paths' (Windows' own
  administrator approval)
- `gui/widgets.py` - the loading bars: percent, time left, a detail line naming the file
  or folder (`BusyPanel`, `ProgressStrip`, `TimeLeft`, `run_with_progress`, `busy`)
- `gui/batchdlg.py` - 'Save exports in' for a batch; `gui/comparewin.py` - Close button
- `../install_progress.py` - what the launcher shows while pip installs

PeterPiper 4.1 (see the manual, sections 6.6, 6.19, 8.7 and 15):
- `graphbuilder.py`, `gui/graphbuilder.py` - graph conditions as rows of dropdowns,
  applied in order, each with 'keeps N of M cells'
- `measure.py`, `excel.py`, `export.py`, `plots.py`, `gui/traces.py` - the low-vs-background
  flag (the 'x bg' column, Include sheet, `Cells vs background.csv`, Prism notes)
- `config.py`, `provenance.py`, `gui/setup.py` - every time from timepoint x the interval
- `transfers.py` - no upload when the results already go into the lab folder
