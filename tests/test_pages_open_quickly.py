"""Opening a page should not pay for work the user has not asked for.

Two things made pages slow to open, measured on 15 December 2026:
- Build Status built every other page (about nine seconds) to report on
  their interface files, the moment it was shown. It now reports on the
  pages already opened and has a button for the full check.
- The statistics, single-cell and transcriptomics pages imported SciPy's
  statistics, statsmodels and scikit-learn at the top, about a second
  before the page appeared. Those load on first use now.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_opening_build_status_does_not_build_every_page(qapp):
    from biointel import shell as shell_module
    window = shell_module.Shell()
    try:
        window.resize(1200, 800)
        window.show()
        window.go(shell_module.NAV_ITEMS.index("Build Status"))
        qapp.processEvents()
        built = sum(1 for p in window._panels if p is not None)
        assert built < len(shell_module.NAV_ITEMS) // 2, built
        text = window.status_page.interface.text()
        assert "pages opened so far" in text

        window.status_page.check_all.click()
        qapp.processEvents()
        assert all(p is not None for p in window._panels)
        assert "pages opened so far" not in window.status_page.interface.text()
    finally:
        window.close()


def test_the_analysis_cores_do_not_import_scipy_stats_until_used():
    code = (
        "import sys; sys.path.insert(0, %r)\n"
        "import biointel.core_stats, biointel.core_singlecell, biointel.core_omics,"
        " biointel.core_proteomics, biointel.core_ptm_advanced,"
        " biointel.core_molecular_assays\n"
        "heavy = [m for m in ('scipy.stats', 'statsmodels.stats.multitest',"
        " 'sklearn.decomposition', 'sklearn.cluster') if m in sys.modules]\n"
        "print(','.join(heavy))\n" % str(ROOT))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True,
                         text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "", out.stdout


def test_the_lazy_stand_ins_still_do_the_real_work():
    import numpy as np
    from biointel import core_singlecell, core_stats

    t = core_stats.stats.ttest_ind([1.0, 2.0, 3.0], [4.0, 5.0, 6.0])
    assert t.pvalue < 0.05
    reject, adjusted, *_ = core_stats.multipletests([0.01, 0.04], method="fdr_bh")
    assert len(adjusted) == 2
    pca = core_singlecell.PCA(n_components=2).fit(np.random.default_rng(0).normal(size=(20, 5)))
    assert pca.components_.shape == (2, 5)
    power = core_stats.TTestIndPower().solve_power(effect_size=0.8, alpha=0.05, power=0.8)
    assert 20 < power < 30
