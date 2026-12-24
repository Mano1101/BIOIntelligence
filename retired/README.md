# Retired: the Home page

The application opened on **Overview** and also had a **Home** page, which was
the previous interface's front page. Two front pages for one application: the
same module tiles, laid out twice, with no rule for which one a user should be
on. MM asked for it to go.

What was on it that existed nowhere else is **not** retired. The "This project"
block -- the saved sequences, the analysis history and the project's files --
is now `biointel/mod_project_record.py` and Overview shows it under the module
cards, next to the counters that already said how many sequences and analyses
there were without ever saying which. The shell writes into those same three
tables; only the page they sit on changed.

`mod_home.py` and `home.ui` are kept here rather than deleted, so the picture
chooser and the module-detail panel can be read if any of it is wanted back.
Nothing imports them.
