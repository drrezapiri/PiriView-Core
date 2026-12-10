# Full imaging migration — Phase 2 correction

Owner authorization: 10 December 2026, image loading, visualization and navigation source reuse only.
Source: drrezapiri/PiriView-Full main `2d65b648537d306f8227b9dded6673637006e976`.
Target baseline: drrezapiri/PiriView-Core `0d3ed7fc2c8e32921cc9c90efb42ef403ebaa8f6`.
Checkpoint branch: `checkpoint/pre-full-imaging-parity-20261210`.
Development branch: `development/full-imaging-parity`. Main is not a delivery target.

## Inspection and source-to-target mapping (recorded before implementation)

The complete current Core package and its tests were inspected. The active Full
application is `src/PiriView_v360.py`; v361 exists only as a build/check script.
Full's modular foundation was inspected; it has no migrated imaging UI and is not
the visual reference. The v320–v360 regression checkpoints were inspected for
geometry, assignment, native rendering, synchronization, W/L, PET and crosshairs.

| Full source | Target boundary | Transfer |
|---|---|---|
| `piriview_nav2.py`: Nav2CellState, Nav2NavigationCore | `navigation/nav2.py`, `navigation/service.py` | Direct Nav2 authority; service adapted from Full modular foundation |
| `piriview_nav2_axial.py`: Nav2AxialEngine | `imaging/axial.py` | Direct numerical implementation, package imports; narrow correctness/integration changes documented below |
| `piriview_nav2_mpr.py`: Nav2MprEngine | `imaging/mpr.py` | Direct plane extraction, geometry, bounded DICOM volume cache |
| `piriview_nav2_geometry.py` | `navigation/geometry.py` | Direct strict nearest-plane and verified cross-frame CT/PT mapping |
| `piriview_nav2_crosshair.py` | `navigation/crosshair.py` | Direct pixel↔LPS and locator calculations |
| `piriview_io.py` | `imaging/discovery.py` | Direct file classification and NIfTI inspection helpers |
| v360 NrrdSliceProxy, deterministic_nrrd_uid, open_nifti_ct_volume, open_nrrd_volume | `imaging/models.py`, `imaging/loading.py` | Extract volume/geometry algorithms; remove UI and segmentation side effects |
| v360 open_unified_paths, open_dicom_filepaths_unified, open_directory_unified | `imaging/loading.py`, `ui/open_dialog.py` | Adapt discovery, Add/Replace review and DICOM grouping to transactional Core service |
| v360 nav2_set_slice_v355_base, nav2_set_orientation_v355_base, nav2_v356_* | `navigation/service.py` | Adapt orchestration to explicit imaging-service inputs; keep numerical helpers and cell ownership |
| v360 nav2_store_native_display_defaults, nav2_pet_colormap_rgb, get_fusion_colormap_lut (reference PET color tables only) | `rendering/display.py`, controller | Extract display defaults and PET lookup algorithms |
| v360 __init__ imaging toolbar, series panel, slider, splitter; setup_menu_bar_and_toolbar; create_*_icon; apply_ui_theme | `ui/full_controls.py`, `ui/resources.py`, `ui/main_window.py` | Extract established visual controls, labels, sizes, icons and styles; integrate with Core controller |
| v360 SeriesListWidget, create_series_thumbnail_*, add_series_browser_item | `ui/series_panel.py` | Extract thumbnail browser and series drag payload |
| v360 DicomImageWidget, _Nav2Viewport*EventFilter | `ui/viewport.py` | Adapt rendering and interaction semantics to cell-addressed controller; remove measurement/segmentation hooks |
| v360 show_advanced_view_settings_dialog, render_inactive_collage_snapshot_v333_original | `ui/display_controls.py`, `ui/viewport.py` | PET dialog and four-corner overlays; bind to originating Nav2 cell |
| v360 save_collage_workspace_state, restore_collage_workspace_state, restore_collage_splitter_sizes | `ui/workspace_state.py` | UID-keyed settings snapshots, active cell, splitter ratios; no automatic image-path reopening |
| `piriview_remote.py`: RemoteDataSourceManager | `imaging/remote.py`, `ui/open_dialog.py` | Direct HTTP(S) download/cache, progress/cancel, guarded ZIP extraction; Core cache namespace |
| v360 save_image_unified, export_current_image_nifti_unified, build_nifti_affine | `ui/save_dialog.py`, `imaging/export.py` | Scalar-image-only Save As, LPS→RAS affine and ZYX→XYZ storage; no segmentation exports |
| Full modular app/controller.py, ui/main_window.py, ui/viewport.py | Core application/controller and presentation boundaries | Architectural reference only; not the placeholder UI |
| Full tools/test_v344–v358* | Core tests | Adapt executable state/numerical checks; historical source-string checks are not runtime verification |

## Functionality inventory and dependency decisions

| Area | Observed Full implementation | Migration scope |
|---|---|---|
| Open | Ctrl+O multi-file dialog; directory recursion; mixed DICOM/NIfTI/NRRD; Add/Replace/Cancel; duplicate paths | Included |
| Data browser | Series UID grouping; descriptions/numbers/modality; 128-pixel thumbnail and count badge; details dialog; click/drag assignment | Included; study/patient metadata retained (Full list is flat, not a study tree) |
| DICOM | Header discovery, geometry ordering, per-slice rescale, MONOCHROME1 inversion, RGB→luminance, single-file multiframe | Included; decoder availability remains format-dependent |
| Volume formats | Scalar 3D only; NIfTI XYZ→ZYX and RAS→LPS, orthonormal affine check; SimpleITK NRRD LPS metadata; shared slice proxies | Included |
| UI | File / View / Tools imaging menus, left Studies / Series browser, compact toolbar, vertical slider, light/dark theme, blue selected border, four-corner overlays | Transferred. Full’s default right panel contains excluded analysis tools; Core starts it collapsed and retains Full’s older imaging-only View palette as an optional panel. This is a declared layout difference. |
| Layout | Single, 1×2, 1+2, 2×2; resizable splitters; double-click maximize; viewport swaps | Included |
| Navigation | Nav2 per-cell assignment/orientation/index/WL/PET/zoom/pan; ordinary wheel addresses hovered pane without selecting it | Included |
| Controls | Left-drag W/L (2 units/pixel); right/middle pan; Ctrl-wheel zoom; arrows/Page keys slices; R fit; +/- zoom | Included |
| W/L and PET | Abdomen, Lung, Bone, Liver, CNS, Stroke, Custom; PET range, Auto and colormaps in native units | Included; no invented SUV conversion |
| Sync | Same-series same-orientation exact index; different-series same-orientation patient planes; guarded CT/PT cross-frame mapping | Included, without proportional index fallback |
| Crosshair/locators | Explicit patient-point navigation; orthogonal locator lines do not move targets; direct click/drag filter | Included |
| Oblique | Legacy global-state resampler, locator previews and rotation handles exist; v360 Nav2 toolbar explicitly disables Oblique; native MPR accepts A/C/S only | Disabled in Core. Legacy oblique is not migrated or verified. Enabling it requires adapting the source patient-plane sampler and interactive controls to Nav2, not installing the legacy global viewer. Full legacy menu entry is also disabled in Core so it cannot bypass Nav2. |
| Slab/projection | Legacy single/average/MIP/MinIP/stddev code and controls exist; Nav2 native frame path does not call it | Preserve controls and adapt the existing reducer through Nav2, without a second navigation engine |
| Session layout | QSettings layout/splitters and assignment snapshots | Include Core-specific settings namespace; no Full private configuration transfer |
| Segmentation NIfTI role review/attachment, independent structures | Unified Open depends on segmentation model/import/export | Excluded by owner scope. Review label-like input; allow explicit image-only loading, never silently import labels |
| URL / archives | Direct HTTP(S) files and ZIP download/extraction via `piriview_remote.py` | Implemented; deterministic mocked transport/extraction tests pass; live providers unverified |
| Authenticated Drive | `piriview_gdrive.py`, credentials/provider/account flows | Not transferred: requires an additional cloud-provider/authentication scope decision. Direct links and locally downloaded images remain supported. |
| Save Image | Full File > Save As > Image, left export button, NIfTI scalar volume output | Implemented image-only portion; intensity and affine roundtrip verified. Segmentation options excluded. |
| Load Project / recovery / batch | Segmentation archive, workspace restoration, authentication/batch state | Excluded; cannot claim whole-project loading parity |
| Fusion/3D/measurements/AI | Separate analysis/rendering/workspace systems | Excluded by owner scope |
| Series removal | Full inspected context menu exposes Details; reset clears sources | Core must clear every affected cell/cache/overlay when removing a series |

## Implementation boundaries and deliberate adaptations

- **Reused:** the Nav2 state engine, strict patient-plane matcher, guarded CT/PT matcher, crosshair/locator numerical helpers, axial/MPR sampling conventions, DICOM display defaults, Qt compatibility module, thumbnail and drag code, vector icons and theme resources. `navigation/nav2.py`, `geometry.py`, `crosshair.py` retain donor numerical code. `piriview_navigation_core.py` was inspected but deliberately not installed as a second authority.
- **Adapted:** v360 loading, UI callbacks, rendering, menus, layout/snapshot restoration and image-only export. Core does not import the v360 monolith or the Full modular placeholder UI. The Full architecture document and modular service/controller/window/viewport were read as boundary references.
- **New integration:** transactional catalog preparation/commit; explicit controller events; the imaging-service boundary; per-frame/shared enhanced-DICOM transforms; volume-format geometry adapters; removal that clears affected cells and remaps surviving series indices. The old simplified navigation module is removed. Old standalone `dicom_loader.py`, `image_volume.py` and `window_level.py` APIs remain for compatibility, but the workstation does not import or instantiate them.
- **Single ownership:** the catalog owns NIfTI/NRRD arrays and slice proxies share that array. Nav2 MPR owns a bounded decoded-DICOM volume cache. A viewport owns only its current 2D frame/pixmap. All persistent per-cell slice/orientation/display values live in Nav2.
- **Correctness changes:** physical row/column spacing is honored in the axial renderer; the same zoom/pan transform applies to every pane. Revisiting an orientation restores its remembered index; the initial orientation change uses the source patient-center transition. Enhanced DICOM applies per-frame/shared rescale. NIfTI/NRRD physical geometry now reaches Nav2. Green/Magenta use Full’s existing reference-PET color formulas rather than the native helper’s grayscale fallback.
- **Slabs:** Full’s existing bounds and single/average/MIP/MinIP/stddev reducers are connected to the Nav2 frame path. This makes the existing controls functional without introducing global legacy navigation. Slab materialization has not been stress-tested on large volumes.
- **Display differences:** Core identifies itself as PiriView Core. Full’s authentication/status, analysis panes, Fusion tab, 3D and segmentation buttons are absent. The optional right View palette is source-derived but is not Full v360’s default analysis palette. CT presets remain available for other scalar modalities in Core; PET has its own native-unit controls. No SUV conversion is invented. Debug UID overlay text is replaced by Full’s normal four-corner image information.
- **Data restrictions retained:** scalar 3D NIfTI/NRRD only; sheared NIfTI grids rejected. Full’s standalone NIfTI CT/HU default is preserved and exposed in metadata. Native A/C/S planes follow acquisition axes; no new world-axis reslicer is claimed. RGB DICOM uses Full’s luminance conversion. Multiple multiframe files in one series and irregular-stack MPR are not established compatibility claims.
- **Safe open:** cancellation and failed replacement retain the previous catalog. Cancellation is checked between discovery/decode steps and download chunks; an individual native decoder/read may block until it returns. Unsupported/corrupt series are reported. This is not a worker-thread loading implementation.

## Verification results — 10 December 2026

Environment: Linux x86_64, Python 3.12.16; PySide6 6.12.1, pydicom 3.0.2,
NumPy 2.5.5, NiBabel 5.5.0, SimpleITK 2.5.8, pytest 9.2.0.
All image inputs were generated synthetic data; no patient files were used.

| Check | Exact result | What it establishes |
|---|---|---|
| `python -m pip install -e ".[test]"` | PASS | Independent package and console entry-point installation |
| `QT_QPA_PLATFORM=offscreen python -m pytest -q` | **64 passed, 14 subtests passed in 4.75 s** | Existing standalone APIs plus transferred loading/display/navigation behavior |
| `QT_QPA_PLATFORM=offscreen python tools/verify_imaging_ui.py --output docs/verification` | **Synthetic GUI smoke passed** | Loaded A/C/S CT + PET, 2×2 layout, light/dark rendering, crosshair/locators, PET dialog, active PET-to-single swap; every viewport has a non-null pixmap and no render error |
| Same command with `--full-source ../PiriView-Full/src` | **Synthetic GUI smoke passed** | Unmodified Full v360 and Core both launched and rendered the same synthetic study; screenshots inspected visually, not a pixel-equality assertion |
| Installed `piriview_core.app.run()` from `/tmp`, event-loop exit after 500 ms | **PASS, exit 0** | No Full modules loaded and no source-checkout dependency |
| `git diff --check` | PASS | No whitespace errors in changed tracked files |

The 64 tests comprise 27 retained non-navigation tests, 12 Nav2/state/geometry tests,
10 format/loading/export tests, 10 real Qt interaction tests and 5 display/remote tests.
The 14 subtests belong to the retained baseline tests and are reported separately.

The historical Full checkpoints v320–v360 were inspected. Relevant behavior from
v344 (native rendering/aspect/slider), v345b (exact same-series sync), v346/d
(patient geometry and guarded CT/PT cross-frame matching), v347 (orientation/wheel),
v350–355 (cell-local W/L and PET), v356–358 (crosshair/locator/empty-cell guards) and
v360 (UID-keyed restoration) is exercised through Core service and Qt tests.
The numerical examples in `test_v346d_verified_cross_frame_ctpet_sync_static.py`
and `test_v356_nav2_crosshair_locators_static.py` were adapted directly.
Historical string-presence/static assertions are not counted as behavioral passes.

### Verified behavior

Recursive and explicit DICOM paths; multiple series and identifying metadata;
geometry ordering; DICOM spacing and per-frame intensity transforms; NIfTI and
NRRD affine/orientation conversion; cancellation/failure preserving loaded images;
file deduplication; image-only NIfTI save roundtrip; independent display state;
slice bounds; same/different-series synchronization and mismatch guards;
orientation memory; patient-coordinate roundtrips including oblique acquisition;
linked crosshairs; locator lines; viewport swap/removal; W/L/PET formulas;
physical image fit; Qt mouse/keyboard/slider/series click/drop routing; layouts
and maximize; native PET advanced dialog; settings restoration by UID.

### Implemented but not fully verified

Native Windows rendering, scaling and dialogs; actual operator workflow with
clinical scanner exports; compressed DICOM codecs (optional dependencies declared,
not installed/tested here); live HTTP services/proxies; large-volume memory and
responsiveness; arbitrary modality/transfer-syntax combinations. The File picker
and save dialogs are implemented from Full, but native OS dialogs were not driven
interactively in the offscreen run. Automated tests exercised the underlying
opening pipeline, cancelled Open dialog choice, series drop and export directly.

### Missing functionality / dependencies / acceptance

This is a functioning migration branch, **not a certification of complete Full parity**.
Legacy oblique resampling/rotation handles/preview locators are missing; active
Nav2 A/C/S is implemented. Authenticated Drive browsing requires a separately
approved provider/auth dependency. Full project/recovery/batch, segmentation-only
imports/attachments/exports, Fusion and analysis workspaces require excluded
subsystems and are not implemented. No credentials, models, private configuration,
patient data or those subsystems were transferred. There is no outstanding external
blocker for running Core's implemented local-imaging workflow.

Main remains unchanged. Owner review of the development branch, especially the
Windows experience and declared UI differences, is still required before merge.
No later roadmap phase has been advanced.

## Screenshots and Windows launch

Screenshots are in [verification](verification/):
[light MPR](verification/core-mpr-light.png),
[dark MPR](verification/core-mpr-dark.png),
[PET controls](verification/core-pet-controls.png),
[PET dialog](verification/core-pet-dialog.png),
[single PET](verification/core-pet-single.png).

From PowerShell in your existing **PiriView-Core** checkout (save/commit local edits first):

```powershell
git fetch origin
git switch development/full-imaging-parity
git pull --ff-only origin development/full-imaging-parity
conda create -n piriview-core-parity python=3.12 -y
conda activate piriview-core-parity
python -m pip install -e ".[test,dicom-codecs]"
python -m piriview_core.app
```

On the first switch, Git normally creates the local tracking branch automatically.
If the environment already exists, skip `conda create`. Tests: `python -m pytest -q`.
The optional codec installation broadens pydicom support; it is not evidence that
all compressed datasets are supported. These commands do not update any Full or
PiriView-1.1 checkout. No files need manual line editing.
