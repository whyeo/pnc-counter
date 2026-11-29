# Implemented workflows and next improvements

See the [v0.7 progress tracker](v070-progress.md) for PNC research, completed diagnostics, and pending work.
Version 0.4 introduced the four workflows below.
See the [accuracy workflow guide](accuracy-workflow.md) for definitions and limits.

| Priority | Available implementation | Remaining work |
| --- | --- | --- |
| Reviewed references and accuracy measurements | Verification, manual PNC decisions, grouped validation/test sets, instance/PNC metrics, and count/percentage errors. | Annotate representative fields. Keep an independent test set. Synthetic tests do not establish biological accuracy. |
| Border rules and µm² limits | Border policy/margin, ND2/OME calibration, X/Y overrides, physical area limits, and exports. | Define border, mitotic, and damaged-cell inclusion. Select suitable area limits. |
| Review queue | Flag/border/threshold/shape/area priorities, filters, navigation, reviewer notes, and verification state. | Measure review effort. Retain SAM scores if a calibrated confidence method needs them. Current priorities are heuristics. |
| Candidate PNC spot counts | Separate mode, touching-spot separation, size filters, background subtraction, unique assignment, CSV, labels, and overlays. | Define biological puncta. Test noise, diffuse signal, and projection effects on independent fields. |

Version 0.5 added file/folder drops, immediate filename rows, and raw previews.
It also added saved channel/time/position choices, Advanced settings, and cached hardware detection with explicit redetection.
Other additions included automatic device selection, model downloads, progress stages, and projection caching.
Version 0.7.1 adds Core ML setup by default on Apple silicon, with CPU fallback.

Next engineering work:

1. Add point/box prompts for proposed boundary corrections.
   Keep polygon tools and explicit user acceptance.
2. Add batch resume and retry for selected failed images.
   Add processing of all selected time points and positions; the desktop currently uses one saved selection.
3. Add code signing and more clean-machine installation tests.
   Consider offline PyTorch/model packages for laboratories without internet access.
4. Add physical spot-size/spacing controls and tests across magnifications.
5. Add separate 3D segmentation and tracking where projections are insufficient.
   This changes the measurement definition and needs independent 3D annotations.
