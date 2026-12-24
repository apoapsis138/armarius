"""The desktop's dialogs for the steps a sheet's buttons run
(commands.py): a form drawn from a list of form_spec.DialogFields and
checked with form_spec, so the core's own rules accept and refuse its
entries; a searchable list
to choose from; and a yes-or-no question.

A field's kind picks its widget: a line for text and numbers, a box for
multi-line text, a drop-down for a choice, a tick box for a check, and a
plain line for read-only information. A "picker" field is a button
showing its value that runs the field's chooser (its core steps, each as
a window over the form), or, holding a list, the list with Add, Edit and
Delete; one with neither is shown read-only.

`run_steps` runs a chain of steps as windows; the window runs a button's
steps the same way, in place.
"""
