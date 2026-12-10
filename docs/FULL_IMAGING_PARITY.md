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
| v360 nav2_store_native_display_defaults, nav2_pet_colormap_rgb | `rendering/display.py`, controller | Extract display defaults and PET lookup algorithms |
| v360 __init__ imaging toolbar, series panel, slider, splitter; create_*_icon; apply_ui_theme | `ui/full_controls.py`, `ui/resources.py`, `ui/main_window.py` | Extract established visual controls, labels, sizes, icons and styles; integrate with Core controller |
| v360 SeriesListWidget, create_series_thumbnail_*, add_series_browser_item | `ui/series_panel.py` | Extract thumbnail browser and series drag payload |
| v360 DicomImageWidget, _Nav2Viewport*EventFilter | `ui/viewport.py` | Adapt rendering and interaction semantics to cell-addressed controller; remove measurement/segmentation hooks |
| Full modular app/controller.py, ui/main_window.py, ui/viewport.py | Core application/controller and presentation boundaries | Architectural reference only; not the placeholder UI |
| Full tools/test_v344–v358* | Core tests | Adapt executable state/numerical checks; historical source-string checks are not runtime verification |

## Functionality inventory and dependency decisions

| Area | Observed Full implementation | Migration scope |
|---|---|---|
| Open | Ctrl+O multi-file dialog; directory recursion; mixed DICOM/NIfTI/NRRD; Add/Replace/Cancel; duplicate paths | Included |
| Data browser | Series UID grouping; descriptions/numbers/modality; 128-pixel thumbnail and count badge; details dialog; click/drag assignment | Included; study/patient metadata retained (Full list is flat, not a study tree) |
| DICOM | Header discovery, geometry ordering, per-slice rescale, MONOCHROME1 inversion, RGB→luminance, single-file multiframe | Included; decoder availability remains format-dependent |
| Volume formats | Scalar 3D only; NIfTI XYZ→ZYX and RAS→LPS, orthonormal affine check; SimpleITK NRRD LPS metadata; shared slice proxies | Included |
| UI | Menu bar, left Studies / Series browser, compact imaging toolbar, right View palette, vertical slider, light/dark theme, blue selected border | Included; unrelated workspace buttons excluded |
| Layout | Single, 1×2, 1+2, 2×2; resizable splitters; double-click maximize; viewport swaps | Included |
| Navigation | Nav2 per-cell assignment/orientation/index/WL/PET/zoom/pan; ordinary wheel addresses hovered pane without selecting it | Included |
| Controls | Left-drag W/L (2 units/pixel); right/middle pan; Ctrl-wheel zoom; arrows/Page keys slices; R fit; +/- zoom | Included |
| W/L and PET | Abdomen, Lung, Bone, Liver, CNS, Stroke, Custom; PET range, Auto and colormaps in native units | Included; no invented SUV conversion |
| Sync | Same-series same-orientation exact index; different-series same-orientation patient planes; guarded CT/PT cross-frame mapping | Included, without proportional index fallback |
| Crosshair/locators | Explicit patient-point navigation; orthogonal locator lines do not move targets; direct click/drag filter | Included |
| Oblique | Legacy resampler/locators exist; v360 Nav2 toolbar explicitly disables Oblique; native MPR accepts A/C/S only | Keep visibly disabled as in active Full; legacy resampler integration is an unresolved imaging dependency, not claimed parity |
| Slab/projection | Legacy single/average/MIP/MinIP/stddev code and controls exist; Nav2 native frame path does not call it | Preserve controls and adapt the existing reducer through Nav2, without a second navigation engine |
| Session layout | QSettings layout/splitters and assignment snapshots | Include Core-specific settings namespace; no Full private configuration transfer |
| Segmentation NIfTI role review/attachment, independent structures | Unified Open depends on segmentation model/import/export | Excluded by owner scope. Review label-like input; allow explicit image-only loading, never silently import labels |
| URL/Drive loading | `piriview_remote.py`, `piriview_gdrive.py`, download/extraction/provider/auth integration | Dependency must be separately reviewed; not silently copied |
| Load Project / recovery / batch | Segmentation archive, workspace restoration, authentication/batch state | Excluded; cannot claim whole-project loading parity |
| Fusion/3D/measurements/AI | Separate analysis/rendering/workspace systems | Excluded by owner scope |
| Series removal | Full inspected context menu exposes Details; reset clears sources | Core must clear every affected cell/cache/overlay when removing a series |

## Verification status

Implementation has not yet been verified. This document will be updated with exact
commands/results and remaining differences; it is not a claim of complete parity.
