# Retired build scripts

Nothing in this folder is used. It is kept because it was once the build,
and because deleting a thing is a poor way to explain why it went.

Until this release the project had **three** build chains living side by
side, and the top-level ones were the ones a person reached first:

| What was here | Why it is retired |
|---|---|
| `BIOINTELLIGENCE.spec` | A second PyInstaller spec, at the top level, competing with `packaging/BIOINTELLIGENCE.spec`. It pointed its icon at `installer/biointelligence.ico`, a file that has never existed, and it collected every submodule of `biointel`, which drags in every optional dependency at build time. |
| `build_windows.bat` | Ran `python -m pytest -q` — the whole suite in one process. That aborts at interpreter shutdown on memory held by the Qt windows, **after** every test has passed, so pytest returns non-zero and the script concluded "the test suite failed" and refused to build. This is the reason a build could not be completed. |
| `build_installer.bat` | Compiled `installer\BIOINTELLIGENCE.iss`, a third installer script, and then printed that the result was in `installer\Output` when that script wrote to `dist_installer`. |
| `MAKE_WINDOWS_APP.bat` | The one-click wrapper over the two above, so it inherited both faults. |
| `build_editions.bat`, `BIOINTELLIGENCE.nsi` | An NSIS chain for three "editions" that differ only in which data profile the installer offers afterwards. The Packages page now collects data by stage inside the application, which is what those editions were for. |
| `installer-BIOINTELLIGENCE.iss` | The third Inno Setup script. |
| `stale-artifacts/` | Three 18 MB installers built from an earlier source tree, and a 27 MB copy of that tree staged under `installer/src`. Neither matches the current code. |

There is now one build script, `packaging/BUILD_WINDOWS.bat`, one spec and
one installer script. If you want any of the above back, take the behaviour
rather than the file: each of them had a fault that the current one fixes.
