PiriView Core — Development Roadmap
1. Objective
Develop PiriView Core into a lightweight, modular, open-source medical imaging workstation for visualization, segmentation, quantitative analysis, and research data export.

The project follows a gradual development plan over approximately six months, with meaningful, independently testable increments. This is a planning horizon, not a fixed deadline or a reason to accelerate or artificially delay development.

PiriView Core is a separate project from PiriView-1.1 and PiriView-Full. Earlier experience may inform design decisions, but the Core repository has its own implementation, development history, and priorities.
2. Master development plan
Phase	Scope	Status
1	Basic DICOM viewer	Implemented
2	Advanced image visualization	Current priority
3	Segmentation	Planned
4	Segmentation operations and measurements	Planned
5	Quantitative analysis and 3D visualization	Planned
6	Integration and research readiness	Planned


Phase 1 — Basic viewer
- [x] Recursive DICOM folder loading and series grouping
- [x] Grayscale image display
- [x] Slice navigation
- [x] Interactive window and level
- [x] Zoom and pan
- [x] Reset zoom and pan
- [x] Geometry-based slice ordering
- [x] Basic automated regression tests
Phase 2 — Advanced image visualization (owner-approved correction, 10 December 2026)
- [ ] Reproduce PiriView-Full v360 image-loading, visualization and navigation experience
- [x] Reuse Full Nav2 as the sole navigation authority in Core's independent modules
- [x] Unified DICOM, NIfTI and NRRD files/folders; series browser, metadata and thumbnails
- [x] Full imaging toolbar, layouts, assignment, slice controls, physical aspect and display styling
- [x] Per-cell W/L, PET display, zoom/pan, A/C/S, synchronization, crosshairs and locator lines
- [x] Preserve checkpoint, source-to-target mapping, parity inventory and proportionate verification
- [ ] Owner review and acceptance before merging; no segmentation/statistics phase advancement
Implemented migration is on the development branch; complete-parity acceptance remains open.
64 automated tests and 14 subtests pass; Linux offscreen GUI comparison completed.
Legacy oblique and excluded-subsystem dependencies are listed explicitly.
See docs/FULL_IMAGING_PARITY.md for scope, dependencies and verification status.
Phase 3 — Segmentation
- [ ] Segmentation data representation
- [ ] Segmentation import and export
- [ ] Segmentation overlay visualization
- [ ] Label creation, selection, naming, and visibility
- [ ] Manual brush and eraser
- [ ] Undo and redo for segmentation edits
Phase 4 — Segmentation operations and measurements
- [ ] Threshold-based segmentation
- [ ] Seeded region growing
- [ ] Basic morphological and connected-component operations
- [ ] Distance and area measurements
- [ ] Region-of-interest measurements
Phase 5 — Quantitative analysis and 3D visualization
- [ ] Segmentation volume and intensity statistics
- [ ] Research-oriented tables and data export
- [ ] 3D segmentation surface visualization
- [ ] Basic 3D interaction
Phase 6 — Integration and research readiness
- [ ] Integrate and refine the main research workflows
- [ ] Improve performance where measured problems justify it
- [ ] Broaden automated and manual verification
- [ ] Improve documentation, installation, and release packaging
- [ ] Establish research validation appropriate to the intended use
3. Current checkpoint and next task
Baseline: main commit 0d3ed7fc2c8e32921cc9c90efb42ef403ebaa8f6.
Preserved remote checkpoint: checkpoint/pre-full-imaging-parity-20261210.
Active branch: development/full-imaging-parity.

The owner explicitly replaced the earlier one-item Phase 2 sequence with Full
image-loading, visualization and navigation parity. Use drrezapiri/PiriView-Full
as the donor, not PiriView-1.1. Only the authorized imaging subsystems may transfer.
The current simplified Core UI is to be replaced, not incrementally redesigned.
Implementation and verification details are maintained in docs/FULL_IMAGING_PARITY.md.

4. Development and prioritization rules
1. Read this roadmap and inspect the current Core repository before recommending the next task.
2. Prioritize functional development. Each session should deliver a bounded, meaningful improvement or address a necessary prerequisite.
3. Do not allow testing, documentation, release preparation, refactoring, or optimization to become a separate chain of tasks unless it is necessary for the active milestone or explicitly approved.
4. Fix blocking problems, crashes, data-loss risks, and material image/geometry correctness issues promptly. Defer non-blocking improvements that are not needed for the current task.
5. Before proposing maintenance, explain why it is necessary now. Use proportionate verification and return to the functional roadmap once the issue is resolved.
6. As a flexible guide, aim for roughly 70% functional development, 20% testing and bug fixes, and 10% documentation and release management. These are not strict quotas and never override correctness or safety.
7. Do not change global priorities, introduce major architectural changes, or initiate a formal release without the project owner's approval.
8. When the owner says "next step" or "continue", identify the highest-priority outstanding roadmap item. Do not automatically extend the previous task beyond its agreed scope.
9. Inspect existing source before suggesting changes. Reuse suitable components rather than creating duplicate implementations. Provide complete replacement files when practical; the owner applies and commits changes unless explicitly authorizing another workflow.
10. Distinguish implemented code, automated test results, and user-confirmed runtime behavior. Do not claim verification that has not been performed.
11. Maintain this roadmap as the single source of truth. Update the checkpoint and completed items when meaningful progress occurs; avoid documentation-only churn after every minor change.
5. Deferred backlog
- Formal v0.1.0 release preparation and version changes.
- README and CHANGELOG consolidation at an appropriate checkpoint.
- Expanded scanner/transfer-syntax compatibility beyond the tested synthetic enhanced-multiframe cases.
- Broader graphical interface automation and release packaging.
- Non-critical performance optimizations and cosmetic improvements.
Review backlog items when they become necessary for an active feature or when the owner explicitly prioritizes them. They must not silently displace Phase 2.
6. Intended use
PiriView Core is research software under active development. It is not intended for clinical diagnostic use. Preserve original image data, geometry, and quantitative meaning throughout development.
