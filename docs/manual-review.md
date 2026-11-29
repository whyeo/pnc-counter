# Correcting and reviewing nuclei

1. Process the images.
2. Select a completed result.
3. Select **Review results**.

A double-click on a result opens the same window.
To continue a saved review, select **Open saved analysis** and select the revision's `analysis.json`.
Review uses the saved projections and thresholds.
It does not need SAM, its checkpoint, or the original ND2/TIFF files.

## Selection and drawing

Click a nucleus or select its display number in the fixed side panel.
Use Ctrl+click to select several nuclei for merge, reject, delete, or flag operations.

| Boundary color | Meaning |
| --- | --- |
| Green | Selected nucleus. |
| Yellow | Flagged nucleus. |
| Blue | Accepted PNC-positive nucleus. |
| Pink | Accepted PNC-negative nucleus. |
| Gray | Rejected object. |

Selection color takes priority over flag color.
The side panel continues to show the flag.

Select DAPI, PNC, DAPI + PNC, or the thresholded PNC image to examine a detection.
The mouse wheel changes zoom around the pointer.
Drag with the middle mouse button, or use the scrollbars, to pan.
**Fit image** restores the full-field view.
Hide overlays to examine the image without labels.

To add a missed nucleus:

1. Select **Add nucleus**.
2. Draw its outline.
3. Press **Enter / Finish** to close and apply the outline.

To replace a boundary:

1. Select exactly one nucleus.
2. Select **Edit outline**.
3. Draw the replacement boundary.
4. Press **Enter / Finish**.

Click polygon vertices or drag a freehand outline.
Right-click removes the last outline point.
**Esc / Cancel** cancels the unfinished outline.
Finish and Cancel appear only while a drawing tool is active.

The side panel keeps **PNC+ / PNC− / Auto**, **Exclude nucleus**, and **Checked & next** visible.
**More actions** contains flags, notes, split, merge, delete, redo, reset, and verified-reference tools.
**Advanced** opens protocol settings, Z evidence, and detailed measurements.

### Spatial numbers and persistent identities

Display numbers run left to right within approximate horizontal rows, then downward.
Rows use centroid positions.
The vertical tolerance is half the median area-equivalent nucleus diameter, with a minimum of one pixel.
Excluded nuclei keep a display number.
List filters and PNC-status or threshold changes keep the same numbers.
Geometry changes can change display numbers.

The internal `MaskID`, review history, and label-array IDs are separate from display numbers.
Each saved revision includes `nucleus_numbering.csv`.
This file maps display number to mask ID, row, and centroid.

A manual outline must contain a connected object with at least three pixels.
Manual outlines bypass automatic nucleus-area limits.
Thus, you can correct small nuclei and partial border nuclei.
An addition or redraw cannot take pixels from another detection.
The application rejects overlaps and identifies the conflicting nucleus.
Delete an incorrect duplicate, merge suitable parts, or draw a smaller outline first.
Add and redraw operations do not run the SVM again.

## Decisions and geometry changes

| Action | Result |
| --- | --- |
| Reject / exclude | Keep the boundary and ID. Remove the nucleus from the denominator and PNC-positive count. |
| Restore nucleus | Return a rejected nucleus to the counts. The current method or manual decision sets its PNC status. |
| Flag for follow-up | Show a yellow boundary and a CSV flag. Keep the nucleus in the counts. |
| Clear flag | Remove the follow-up marker. |
| Delete selected | Remove the geometry from this review. Undo can restore it. |
| Redraw | Replace the boundary. Keep its ID, flag, and acceptance decision. |
| Split | Draw around **one part**. That part and the remaining pixels must form two connected objects of at least three pixels each. |
| Merge | Join the selected masks into one accepted object. Keep the lowest ID. Examine disconnected fragments before you use Merge. |

Split keeps all original pixels and does not remove a cut line.
One part keeps the existing ID.
The other part receives a new ID.
Merge records the original source IDs and a manual geometry edit.
It keeps a follow-up flag if any source mask had that flag.

The application blocks restoration if a rejected mask would substantially overlap an accepted mask.
This prevents double counting.
The original snapshot keeps existing small automatic overlaps.

The saved analysis supplies the PNC method and threshold image.
The window shows the current threshold at the top.
Counts update after each edit.
A background thread calculates geometry measurements again during Save review.
Manual acceptance and rejection take priority over automatic SVM and overlap suppression.
The export keeps these explicit corrections.

Use **Ctrl+Z** to undo and **Ctrl+Y** to redo.
**Reset to original** restores the original geometry and decisions.
You can undo that reset.
Unaffected nuclei keep their IDs.
Undo/redo stacks last for the current window session.
Original snapshots and operation history remain available after save and reopen operations.

Review queues, notes, confirmation state, manual PNC decisions, reference sets, and optional spot counts remain available.
See the [accuracy workflow guide](accuracy-workflow.md).
Geometry changes reset confirmation and manual PNC decisions.
To confirm an empty field, select no nuclei and press **Checked & next**.
Border-excluded detections stay excluded after manual acceptance.

## Saved revisions

Select **Save review** or press Ctrl+S.
Select a parent folder.
The application creates a unique `review-TIMESTAMP-ID` folder there.
Each revision contains its own data:

- `nuclei.csv`, `summary.csv`, `analysis.json`, `images.npz`, and `visualization.png` contain the corrected results.
  Flagged outlines are yellow in the exported visualization.
- `nucleus_numbering.csv` maps spatial numbers to persistent mask IDs.
  The measurement CSV includes `DisplayNumber`; label TIFFs use `MaskID`.
- `nuclei_masks.npz` contains the exact reviewed candidate geometry.
  The CSV and review document store stable IDs and decisions separately from area order.
- `reviewed_labels.tif` contains uint32 labels with zero background and one ID per accepted nucleus.
  It omits rejected objects and keeps flagged accepted objects.
- `review.json` contains decisions, flags, source IDs, timed operations, file checksums, and the original configuration.
- `original_masks.npz` keeps the original geometry for Reset to original.
  The raw image and original results folder are not necessary for that reset.

Save review keeps the original results folder, older revisions, and original batch summary.
The desktop row changes to the newly saved counts and visualization.
The new revision's summary contains the corrected counts.
Resolve flags and examine the review before you use exported labels as a reference.
A flag identifies uncertainty; it does not confirm an annotation.

NPZ files contain numerical arrays and do not need pickle.
The application examines mask/projection checksums when it opens a saved review.
New exports keep exact candidate masks, including overlaps.
Older v0.2 exports can recover masks from their recorded segmentation cache or import.
If only label images remain, a warning identifies possible loss of overlapping mask pixels.

CLI `--masks` imports geometry only.
It does not restore manual decisions or flags.
Open `analysis.json` through the application or `ReviewSession.open` to restore the complete review state.

New review documents use schema version 2.
They include notes, confirmation, reviewer identity, PNC decisions, and measurement-CSV checksums.
The application can read version 1 reviews.
Those detections start unverified because version 1 did not record explicit verification.

## Headless review API

```python
from nucleus_analysis import ReviewSession

review = ReviewSession.open("results/sample-output")
review.mark([12], flagged=True)
review.mark([17], rejected=True)
review.redraw(4, [(120, 80), (145, 82), (148, 110), (118, 108)])
print(review.counts()[0])
directory, counts = review.save("results/reviews")
```

Outline points use zero-based `(x, y)` image coordinates.
CSV centroids use the original one-based MATLAB convention.
Use accepted-label TIFFs with `tools/compare_segmentations.py` to compare a reviewed reference with a model prediction.
