# UI layout and readability — v1.24.0

The v1.24.0 pass addresses three recurring interface problems: compressed controls, clipped explanatory text, and crowded module pages.

## Shared changes

1. `biointel/ui_polish.py` provides `polish_module()` and `make_module_scroll_area()`.
2. `ModuleFrame` now applies the shared polish to each module and places the existing panel inside a vertical/horizontal scroll viewport.
3. Existing tab widgets retain their content but now expose scroll buttons rather than trying to expand every tab label across the available width.
4. Long labels wrap; dense layouts receive a minimum spacing and margin; buttons and input controls receive readable minimum heights; tables receive clearer header and selection behavior.
5. Both light and dark themes use the shared `UI_POLISH_QSS` layer.

## Compatibility and scope

No module analysis function, dataset format, file path, or scientific calculation was intentionally changed. Scrollable module panels and scrollable tab pages can coexist: the outer viewport handles the overall page, while inner tab viewports handle long individual workflows.

## Verification

Run from the project root:

```bash
python -m compileall -q biointel
python -m pytest -q
```

Launch the application at the intended display resolution and inspect the Transcriptomics, Proteomics, Imaging, Research Hub and Molecular Biology pages, especially long tabs and narrow window widths.
