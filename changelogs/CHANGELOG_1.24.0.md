# BIOINTELLIGENCE 1.24.0 — UI layout and readability pass

## What changed
- Added a shared responsive UI polish layer for all working modules.
- Wrapped complete module pages in a scrollable viewport so long forms and panels are not vertically compressed into the available window height.
- Enabled tab-bar scroll controls and disabled tab expansion so long tab names remain accessible on narrower screens.
- Enabled wrapping for long explanatory labels and normalized overly tight layout spacing and margins.
- Improved control minimum heights, group-box padding, table readability, header spacing and splitter handles.
- Preserved existing module logic, analysis workflows, controls, navigation and data processing code.

## Notes
- This is a layout/readability pass, not a redesign of individual scientific workflows.
- Horizontal scrolling remains available when a module contains controls that cannot safely shrink without changing their meaning.
- GUI runtime verification requires the project's PySide6 environment. Compilation and source-level checks are run for this release.
