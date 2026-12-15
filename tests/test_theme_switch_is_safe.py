"""Switching theme must not crash, however many windows have come and gone.

Qt restyles every widget when the stylesheet changes and calls back into
Python on the way. A garbage collection during that walk could delete a
widget Qt was still walking over: the test suite crashed in apply_theme this
way after a few hundred windows had been opened and closed, and a user who
switched theme after closing dialogs could hit the same thing.
"""
import gc


def test_theme_switch_collects_first_and_leaves_collection_on(qapp):
    from PySide6.QtWidgets import QDialog, QLabel, QVBoxLayout

    from biointel import widgets

    # Windows nobody holds any more, kept alive only by a reference cycle --
    # exactly what a collection in the middle of a restyle would delete.
    for _ in range(20):
        dialog = QDialog()
        QVBoxLayout(dialog).addWidget(QLabel("left behind"))
        dialog.cycle = dialog
        dialog.show()
        dialog.close()
    del dialog

    for dark in (True, False, True, False):
        widgets.apply_theme(qapp, dark=dark)
        qapp.processEvents()
    assert gc.isenabled(), "collection has to be switched back on"
    assert qapp.property("biointelFusionSet"), "the base style is set once"
