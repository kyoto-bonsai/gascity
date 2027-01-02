# SPDX-License-Identifier: GPL-3.0-or-later
# Own stand-in activity: same kinds of widget, none of the project's code. A number is a plain float() here.
import json, locale
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GObject
from sugar3.activity import activity
from sugar3.activity.widgets import StopButton, ActivityToolbarButton
from sugar3.graphics.toolbarbox import ToolbarBox
from sugar3.graphics.toolbutton import ToolButton
from sugar3.graphics.alert import Alert
try:
    locale.setlocale(locale.LC_ALL, '')
except locale.Error:
    pass


class Standin(activity.Activity):
    def __init__(self, handle):
        activity.Activity.__init__(self, handle)
        self.rows = []
        tb = ToolbarBox()
        tb.toolbar.insert(ActivityToolbarButton(self), 0)
        b = ToolButton('list-add')
        b.props.accelerator = '<Ctrl>A'
        b.connect('clicked', lambda *_: self.new_row())
        tb.toolbar.insert(b, -1)
        for k in '12':
            b = ToolButton('view-list'); b.props.accelerator = '<Ctrl>' + k
            b.connect('clicked', lambda *_: self.rebuild())
            tb.toolbar.insert(b, -1)
        sep = Gtk.SeparatorToolItem(); sep.props.draw = False; sep.set_expand(True)
        tb.toolbar.insert(sep, -1)
        tb.toolbar.insert(StopButton(self), -1)
        self.set_toolbar_box(tb)
        self.box = Gtk.VBox()
        self.label = Gtk.Label(label='Balance: 0')
        self.store = Gtk.ListStore(GObject.TYPE_INT)
        self.tv = Gtk.TreeView(model=self.store)
        for n, name in enumerate(('Category', 'Description', 'Date', 'Amount')):
            r = Gtk.CellRendererText(); r.props.editable = True
            r.connect('edited', self.edited, n)
            c = Gtk.TreeViewColumn(name, r)
            c.set_cell_data_func(r, self.render, n)
            c.set_min_width(150)
            if n == 1:
                c.set_expand(True)
            self.tv.append_column(c)
        sw = Gtk.ScrolledWindow(); sw.add(self.tv)
        self.panel = Gtk.Button(label='Add credit')
        self.panel.connect('clicked', lambda *_: self.new_row())
        self.box.pack_start(self.panel, False, False, 0)
        self.box.pack_start(sw, True, True, 0)
        self.box.pack_start(self.label, False, False, 0)
        self.set_canvas(self.box)
        tb.show_all(); self.box.show_all()

    def new_row(self):
        self.rows.append(['', '', '2027-01-02', 0])
        self.store.append((len(self.rows) - 1,))
        self.tv.set_cursor(Gtk.TreePath(len(self.rows) - 1), self.tv.get_column(0), True)

    def rebuild(self):
        self.store.clear()
        for i in range(len(self.rows)):
            self.store.append((i,))

    def render(self, col, r, model, it, n):
        v = self.rows[model.get_value(it, 0)][n]
        r.props.text = locale.currency(v, False) if n == 3 else v

    def edited(self, r, path, text, n):
        row = self.rows[self.store[path][0]]
        if n != 3:
            row[n] = text
            return
        if text == 'True+2':
            raise AttributeError('stand-in exception')
        try:
            row[3] = abs(float(text))
        except ValueError:
            a = Alert(); a.props.title = 'Invalid Value'; a.props.msg = 'stand-in'
            a.add_button(Gtk.ResponseType.OK, 'Ok')
            a.connect('response', lambda al, rid: self.remove_alert(al))
            self.add_alert(a)
            return
        self.label.set_markup('<b>Balance:  %s</b>' % locale.currency(sum(x[3] for x in self.rows)))

    def write_file(self, path):
        self.metadata['mime_type'] = self.metadata.get('mime_type') or 'text/plain'
        with open(path, 'w') as f:
            json.dump({'transactions': [{'category': r[0], 'amount': r[3], 'type': 'credit'} for r in self.rows]}, f)

    def read_file(self, path):
        for t in json.load(open(path))['transactions']:
            self.rows.append([t['category'], '', '2027-01-02', t['amount']])
            self.store.append((len(self.rows) - 1,))
