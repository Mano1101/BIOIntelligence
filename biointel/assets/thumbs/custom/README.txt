Your own module pictures go in this folder.
===========================================

Name the file after the module's slot and it replaces the drawing that ships
with the app. Delete it and the drawing comes back. You can also do this from
inside the app: right-click a card on the Home page -> "Use my own picture...".

Accepted formats: .png .jpg .jpeg .webp .bmp
Any size and any aspect ratio works - the picture is centre-cropped, so keep the
subject near the middle. For a sharp card on a high-DPI screen, 600 x 416 or
larger is plenty.

Slot names (one per module):

  sequence.jpg          Sequence Analysis
  variants.jpg          Variants & Domains
  chemistry.jpg         Chemistry
  structure.jpg         Protein Structure
  structlab.jpg         Structure Lab
  dynamics.jpg          Molecular Dynamics
  transcriptomics.jpg   Transcriptomics
  assays.jpg            Lab Assays
  flow.jpg              Flow Cytometry
  imaging.jpg           Microscopy & Imaging
  omics.jpg             Multi-omics
  expression.jpg        Gene Expression
  pathways.jpg          Pathway Analysis
  simulation.jpg        Dynamic Simulation
  cellstim.jpg          Cell Stimulation
  discovery.jpg         Discovery Lab
  design.jpg            Experimental Design

(The extension does not have to be .jpg - use whichever your file is.)

A note on what these pictures are for: they are decoration on the catalogue
page, not results. If you use a real micrograph or a figure from your own work,
that is fine - but the app will still label the panel on the right as an
illustration, because the picture does not come from the data you loaded.


Where the shipped pictures came from
------------------------------------
The pictures currently in assets/thumbs/ were cut out of the design mockup
(assets/mockup_source.png) by tools_extract_mockup_art.py. Their origin is not
recorded in this project, so check that you are allowed to redistribute them
before shipping the app to anyone else.

A licence-free alternative set is in assets/thumbs/_generated/ - abstract
renders drawn from scratch by tools_render_art.py with numpy and PIL, nothing
downloaded from anywhere. Copy those over assets/thumbs/ to use them.
