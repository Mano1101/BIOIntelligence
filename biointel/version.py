"""The application version, in one place.

It used to be written out in the shell and again in four network user-agent
strings, and the copies drifted: a 1.26.0 build still told Europe PMC and
KEGG it was 1.18.0. Anything that needs the version imports it from here, and
this module imports nothing, so a core module can use it without pulling in Qt.
"""

APP_VERSION = "1.0.0"
