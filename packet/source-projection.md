# What is real here and what is a stand-in

**gui jobs, real:** the program files of the activity at the named commit. Checked against the three upstream trees: they differ only in parse.py, and only the translations (po/) and three screenshots are left out, so the interface is in English. It is started with the distribution's `sugar-activity3`; the Sugar 0.121 toolkit; GTK 3; the Sugar datastore, which writes and returns the saved file; the Telepathy account manager; a window manager (metacity) on a virtual display (Xvfb). Text is typed as key events with xdotool. The shown amount and the message are read through the accessibility interface. The saved amount is read from the datastore entry.

**gui jobs, not real:** no Sugar shell or home screen around the activity, no Journal window, no physical display, no collaboration. GSettings are kept in memory. The accessibility bus is a private one.

**Stand-in activity:** kit/standin is ours. It serves only to show that the driver can see a saved number, a message and an exception. Nothing in it is a result about the project.

**table jobs:** parse.py is the real file of each commit. Its Sugar imports are stand-ins. No window, no typing, no saving. These rows show the evaluator on three systems. They are not evidence about the activity.

**Not covered:** the budget screen, other locales than en_US and de_DE, other Sugar or Python versions, real hardware.
