# Smart detect: selecting cells with a rule learned from the analyst's own decisions

PeterPiper 4.5. This document describes the method exactly as implemented
(`app/peterpiper/smartlearn.py`, `gui/smartpick.py`, `gui/smartfolder.py`), what is
stored, how it was tested, and what it does not claim. It is written to be cited and
to let a reader reproduce or criticise the procedure.

## 1. Summary

Smart detect is a second way to analyse a movie in PeterPiper, beside analysis by
hand. Regions of interest (ROIs) are outlined by PeterPiper's unchanged automatic
detector. A regularised logistic regression, fitted only to this analyst's earlier
keep / leave-out decisions on movies of the same kind, proposes which ROIs to keep.
The analyst is shown one by one only the ROIs the rule is unsure about, plus a small
random sample of ROIs it is sure about, and then confirms every decision on the whole
image. The rule's guess is recorded before each answer, so its agreement with the
analyst is measured continuously rather than assumed.

Smart detect changes **which ROIs are included**. It does not change how an ROI is
outlined, tracked, corrected for background or measured: every step is carried out by
the same code as an analysis by hand, and the same choices made by hand give the same
ROIs, the same included cells and the same measured values, number for number
(section 9).

Compartments in 4.5: nucleus and whole cell.

## 2. Terms

- **Movie**: one multi-channel time series (one `.nd2` file, one position).
- **Kind of movie**: the tuple (channel names in the order the movie stores them,
  objective, pixel size to three significant digits, and the plan). The **plan** is
  the ordered list of (compartment, channel) pairs to outline, e.g. nucleus on Cy5.
  One memory exists per kind and per user; nothing learned for one kind is used for
  another.
- **Lead compartment**: the first pair of the plan. The rule decides on its ROIs; a
  second compartment (e.g. the whole cell around a nucleus) follows its cell.
- **Kept / left out**: an ROI is included in the analysis or not. A left-out ROI
  stays in the saved file, unticked; it is still tracked and can be ticked again.

## 3. Procedure for one movie

1. **Kind.** The movie's channels, objective and pixel size are read. If no memory
   exists for this kind, the analyst is asked once what to outline (nuclei, whole
   cells or both), on which channel (by choosing among pictures), and which of three
   outline widths fits best. These answers are kept for the kind.
2. **Earlier analyses (once per kind).** The analyst's earlier analyses of movies
   with the same channels are listed, each with how it was made. Only the rows the
   analyst ticks are read (section 7). Nothing is used without that confirmation.
3. **Background.** The first background region proposed by PeterPiper's background
   proposer is taken; it is shown in step 7 and can be changed there.
4. **Outlines.** AUTO-DETECT outlines the lead compartment on the first frame analysed,
   with the kind's outline width. Its code and parameters are those of an analysis by
   hand.
5. **Descriptors and guess.** The descriptors of section 4 are computed for every ROI.
   If a rule exists (section 5), each ROI gets a probability *p* of being kept; ROIs
   with *p* < 0.5 are unticked.
6. **Questions.** The ROIs of section 6 are shown one at a time ("Keep this cell?";
   answers: keep, leave out). Where a rule exists its guess is recorded before the
   answer is given.
7. **Whole-image confirmation.** All ROIs are shown on the frame: kept, left out, and
   the background region. A click on an ROI flips it. The analyst confirms. The
   movie's ROIs with their final decisions are then added to the memory, and the rule
   is refitted for the next movie.
8. **Tracking and measurement.** As in an analysis by hand.
9. **Record.** The analyst confirms the cell type (pre-filled from the file name when
   it names a known cell line) and what each channel was used for. The run is saved
   and exported with the standard outputs.

With several movies or a folder, the next movie is opened and steps 3 to 5 are
computed in the background while the current movie is being answered.

## 4. Descriptors of an ROI

Computed on the frame the ROI was outlined on, from raw counts. For *C* channels there
are 3 + 2*C* descriptors.

| Descriptor | Definition | Transform |
|---|---|---|
| area | ROI area in um^2 | natural log (floor 0.001) |
| circularity | 4 pi *A* / *P*^2, with *P* the perimeter of the mask (scikit-image `perimeter`) | none |
| edge | 1 if the ROI's bounding box reaches into the outer 6 um of the image, else 0 | none |
| SNR, per channel | (mean inside the ROI - *b*) / *s* | log(1 + max(SNR, 0)) |
| relative SNR, per channel | SNR divided by the 95th percentile of the SNR of all ROIs of this movie in that channel | none |

*b* is the 25th percentile of the pixels in a ring around the ROI (the mask dilated by
max(2 px, 3 um), minus the mask, within a 6 um margin of the bounding box). *s* is the
channel's background pixel noise: 1.4826 x the median absolute deviation of the pixels
at or below the image median. Non-finite values are set to 0. The relative SNR makes
the rule less dependent on exposure and expression level, which differ between dishes.

## 5. The rule

A logistic regression with an L2 (ridge) penalty.

- **Standardisation.** Each descriptor is centred and scaled by its mean and standard
  deviation over the training ROIs (a standard deviation below 1e-9 is replaced by 1).
- **Model.** *p* = 1 / (1 + exp(-(w . x + b))), with the argument clipped to
  [-30, 30].
- **Objective.** Negative log-likelihood + (lambda / 2) |w|^2, lambda = 1.0. The
  intercept is not penalised.
- **Fit.** Newton's method from w = 0, b = 0, at most 60 iterations; 1e-8 is added to
  the Hessian's diagonal; a step whose largest component exceeds 5 is scaled down to
  5; iteration stops when the largest component of the step is below 1e-9. There is
  no random element: the same decisions always give the same rule.
- **Training set.** All ROIs of all movies of this kind remembered for this user (at
  most the last 400 movies), each with the analyst's final decision after the
  whole-image confirmation.
- **Minimum data.** No rule is fitted with fewer than 20 ROIs, fewer than 5 kept or
  fewer than 5 left out. Until then every ROI is kept by default and only ROIs that
  PeterPiper's plain checks find unusual are asked about (at most 6).
- **Decision.** Kept when *p* >= 0.5.

The model is deliberately small. A movie contributes tens of ROIs, a user tens of
movies; a linear rule on a handful of interpretable descriptors can be fitted
stably from that, inspected, and refitted in milliseconds after every movie.

## 6. Which ROIs the analyst is asked about

- **Unsure.** ROIs with 0.25 < *p* < 0.75, closest to 0.5 first, at most 6 per movie.
- **Spot checks.** 2 ROIs per movie, drawn at random without replacement from the
  ROIs that are *not* in the unsure set. The generator (NumPy `default_rng`) is seeded
  from a SHA-1 hash of the movie's content fingerprint, so the same movie always gets
  the same spot checks.
- **Order.** Unsure ROIs and spot checks are shown in one random order (same
  generator), so the analyst cannot tell which is which.
- **After that**, every ROI is shown on the whole image (step 7); the one-by-one
  questions never replace that confirmation.

## 7. Self-assessment

- **Agreement.** For every ROI asked one by one while a rule exists, the rule's guess
  (*p* >= 0.5) is stored before the answer. The window shows "Agreed with you on *a*
  of the last *n* cells" over the last 50 such ROIs, once 10 exist. Spot checks are
  also counted separately: they estimate the error among ROIs the rule was sure of.
- **Trust.** When the rule agreed on at least 27 of its last 30 guesses, the kind is
  treated as known: a movie then gets one spot check in about one movie in three
  (decided by a hash of its fingerprint) instead of two in every movie. If agreement
  falls below 27 of 30, two spot checks per movie resume without any action by the
  analyst. Unsure ROIs are always asked, and the whole-image confirmation always
  takes place.
- **Held-out score.** When earlier analyses are read (below), each is predicted by a
  rule fitted to all the others (leave-one-movie-out), and the result is reported as
  ROIs right of ROIs total, separately for kept and left-out ROIs, before the analyst
  decides whether to use what was learned.

### Learning from earlier analyses

Offered once per kind. Each earlier analysis is listed with its date, channels,
compartment, the numbers of ROIs kept and left out, and how it was made:

| Shown as | Meaning | Ticked at first |
|---|---|---|
| picked by hand | at least half of its ROIs were added by hand | yes |
| checked by hand | found by AUTO-DETECT, and an ROI was left out, removed or added by hand | yes |
| auto-detect, never checked | found by AUTO-DETECT and not changed | no |
| not known if checked | saved by a version before 4.5 with every ROI kept | no |
| another compartment / movie not on this computer | cannot teach this kind | cannot be ticked |

From 4.5 on a run records how many ROIs were added or removed by hand. Runs of
earlier versions do not, and an ROI's stored origin flag cannot be used for it
(tracking marks every seed ROI as manual); such a run counts as checked only if an
ROI is left out in it.

For a ticked analysis the movie's frame is read once (nothing is written). Its ROIs
are positives or negatives as the analyst left them, and the ROIs AUTO-DETECT outlines
on that frame which the analyst did not have are added as negatives. An analysis made
with smart detect itself is never offered, and a movie is never learned from twice.

## 8. What is stored, and where

- **Per kind and user:** one JSON file in the user's own PeterPiper folder
  (`Smart detect/`): the kind, the plan, the outline width, the last cell type, and
  per movie the descriptors and decisions of its ROIs, plus the log of guesses and
  answers (last 500). No image and no pixel is stored. "What PeterPiper has learned"
  lists the kinds; "Forget" moves a kind's file to the Recycle Bin / Trash.
- **Per run:** the saved ROI file records that the movie was done with smart detect,
  the kind and plan, the cell type, each channel's use, the numbers of ROIs outlined,
  asked, spot-checked, changed in the confirmation and kept, the rule's parameters
  when one was used, and a Methods paragraph (section 11). It also records the
  numbers of ROIs added and removed by hand.
- Nothing leaves the computer. No network is used.

## 9. Relation to measurement

Smart detect drives the analysis window's own functions (background, AUTO-DETECT,
include / exclude, tracking, export). The developer test
`dev_tests/test_v45_smart.py`, part D, performs the same choices once through smart
detect and once through the window's controls and requires identical ROIs (masks and
positions), identical included cells and identical exported measurements, compared
value by value.

## 10. Validation and limits

What has been tested (PeterPiper's developer tests, synthetic movies with known
bright and dim nuclei): the fit is deterministic; nothing is learned below the
minimum data; unsure ROIs and spot checks are selected as described; a guess is
recorded before its answer and taking an answer back removes it; the leave-one-out
score is computed as described; one file per kind; another pixel size is another
kind; a three-movie run in which the simulated analyst keeps bright and leaves out
dim nuclei leaves the dim ones out by itself from the second movie on.

What is **not** claimed:

- **No accuracy figure on real data.** No hand-annotated ground truth existed for the
  movies available during development. Agreement with one analyst is reported per
  kind as it accumulates; it is a property of that analyst, that kind and those
  movies.
- **The rule reproduces a preference, not a truth.** It can only separate ROIs along
  the descriptors of section 4. A criterion that depends on something else (cell
  cycle stage, morphology beyond roundness, a neighbour) cannot be learned, and will
  show as low agreement.
- **It cannot add an ROI.** Cells AUTO-DETECT does not outline are not proposed. They
  can be added by hand afterwards in the analysis window.
- **Small samples.** Twenty ROIs are the minimum, not a sufficient number. Early
  agreement figures have wide uncertainty: 27 of 30 has an exact 95 % binomial
  interval of about 74 % to 98 %.
- **Spot checks sample only the "sure" ROIs,** two per movie. They detect a rule that
  is confidently wrong but do not bound its error tightly within one movie.
- **Selection bias is possible by design.** The rule learns the analyst's choices,
  including any systematic preference (for example for bright cells). The numbers of
  ROIs outlined, kept and left out are recorded with every run so that the selection
  can be reported.
- **Drift.** A change of imaging settings within a kind (exposure, a new batch of
  dye) is partly absorbed by the relative SNR, but not fully; falling agreement is
  the signal.

## 11. Reporting

Every movie done with smart detect carries a generated paragraph in its saved file
and its exported Methods text, of this form (numbers filled in per movie):

> ROIs (nucleus, on Cy5) were outlined by AUTO-DETECT and selected with PeterPiper's
> smart detect (4.5.0): of 58 outlined, 6 were shown to the analyst one by one (2 of
> them spot checks drawn at random among those the rule was sure about) and the other
> 52 were by a logistic regression (ridge penalty 1; kept at p >= 0.5; asked when
> 0.25 < p < 0.75) on each ROI's log area, circularity, a flag for the outer 6 um of
> the image and, per channel, log(1 + signal-to-noise) and the signal-to-noise
> relative to the movie's 95th percentile, fitted to the analyst's decisions on 412
> ROIs of earlier movies with the same channels and objective. All decisions were then
> shown on the whole image and confirmed by the analyst, who changed 1; 52 ROIs were
> kept and 6 left out (left-out ROIs stay in the file, unticked). Before this movie
> the rule's guesses, recorded before each answer, matched the analyst's answer for 46
> of the last 50 ROIs asked.

A suggested summary sentence for a paper's Methods, to be completed from those
records: "Cells were outlined automatically and selected with PeterPiper's smart
detect (version, reference): a ridge-regularised logistic regression on ROI area,
circularity, image-edge position and per-channel signal-to-noise, fitted to the
analyst's own earlier decisions, proposed which ROIs to include; all proposals were
confirmed by the analyst on the whole image. Across *N* movies, *K* of *M* outlined
ROIs were included, and the rule agreed with the analyst on *a* of *n* ROIs presented
individually."

## 12. Comparison with two published segmentation tools

Before building smart detect, three ways of outlining cells were run on the first
frame of 13 movies (2400 x 2400 px, 0.325 um/px; Cy5, mCherry, GFP and DAPI
channels; one movie without mCherry): Cellpose-SAM (cellpose 4.2.1.1, model `cpsam`,
default thresholds, native resolution), InstanSeg (instanseg-torch 0.1.2, model
`fluorescence_nuclei_and_cells` 0.1.1, pixel size given) and PeterPiper's
AUTO-DETECT (4.5 code, default settings). **There was no hand-drawn ground truth**, so
the figures are counts, timings and agreement between tools, not accuracy.

Objects per frame, median (range) over the 13 frames:

| Target (input channels) | Cellpose-SAM | InstanSeg | PeterPiper |
|---|---|---|---|
| Nucleus of labelled cells (Cy5) | 54 (17-128) | 11 (6-40) | 56 (7-77) |
| Every nucleus (DAPI) | 926 (547-2381) | 880 (272-2212) | 284 (46-524) |
| Whole cell (GFP + DAPI; PeterPiper: GFP, seeded by its nuclei) | 1040 (601-2533) | 1072 (563-2616) | 25 (2-45) |

Agreement, all 13 frames pooled, one-to-one matching at intersection over union
>= 0.5, as matched / only first / only second:

| Target | Cellpose-SAM vs InstanSeg | Cellpose-SAM vs PeterPiper | InstanSeg vs PeterPiper |
|---|---|---|---|
| Nucleus (Cy5) | 144 / 610 / 70 | 262 / 492 / 377 | 145 / 69 / 494 |
| Nucleus (DAPI) | 11634 / 3349 / 1304 | 2888 / 12095 / 588 | 2372 / 10566 / 1104 |
| Whole cell | 14312 / 1452 / 2105 | 64 / 15700 / 244 | 73 / 16344 / 235 |

Time per frame on one laptop (NVIDIA RTX 4060 Laptop GPU, 8 GB; CPU figures taken
while other work was running, so pessimistic):

| | GPU | CPU |
|---|---|---|
| Cellpose-SAM | 13 s | not finished within 360 s (nucleus set-up) |
| InstanSeg | 0.5 s (Cy5 nucleus); whole cell 0.7 s (whole frame in graphics memory) or 7 s (tiled) | 20 s (Cy5 nucleus), 82 s (whole cell) |
| PeterPiper AUTO-DETECT | not used | 3 s (nucleus), 3 s (whole cell) |

Reading of these results, with the comparison sheets (outlines drawn on image crops):

- **Nuclei of labelled cells on their own marker channel** (how these movies had been
  analysed): PeterPiper's detector outlined the labelled nuclei tightly and included
  dim ones. Cellpose-SAM tended to outline the whole lit cell rather than the nucleus
  and skipped dim cells; InstanSeg outlined only the brightest nuclei. In three movies
  with earlier analyses, PeterPiper reproduced all 195 accepted ROIs, which is
  circular (they had been made by the same detector); Cellpose-SAM matched 72 and
  InstanSeg 51 of them at IoU >= 0.5.
- **Whole cells in a confluent layer:** both published tools outlined essentially
  every cell and agreed with each other on about nine in ten; PeterPiper's detector
  found few, large regions that often merged touching cells, and almost none in dense
  fields.
- **Every nucleus by DNA stain:** the published tools found about three times as many
  as PeterPiper's detector, which is built to pick isolated, well-defined nuclei.

Consequences for 4.5: AUTO-DETECT is kept for nuclei on a marker channel. Smart
detect's selection rule is independent of where the outlines come from, so a
published whole-cell segmenter can be placed in front of it later; neither is part
of PeterPiper 4.5. Both tools outline every cell, labelled or not, so a selection
step is needed after them in any case. Licences as stated by their distributors at
the time: InstanSeg code and model Apache-2.0; Cellpose code BSD-3-Clause, with a
note in its documentation that its models are trained on data licensed for
non-commercial use.

## 13. References

Check each against the publisher's page before citing; preprints may since have
appeared in journals.

1. Pachitariu M, Rariden M, Stringer C. Cellpose-SAM: superhuman generalization for
   cellular segmentation. bioRxiv (2025).
2. Goldsborough T, et al. InstanSeg: an embedding-based instance segmentation
   algorithm optimized for accurate, efficient and portable cell segmentation.
   arXiv:2408.15954 (2024).
3. Hastie T, Tibshirani R, Friedman J. The Elements of Statistical Learning, 2nd
   edition. Springer (2009). Sections 4.4 (logistic regression) and 3.4 (ridge
   penalty).
4. van der Walt S, et al. scikit-image: image processing in Python. PeerJ 2:e453
   (2014).
