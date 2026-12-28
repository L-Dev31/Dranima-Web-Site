import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import copy
import json
import os
import re
from html import escape, unescape
from datetime import datetime
from collections import OrderedDict

try:
    from PIL import Image, ImageTk
except ImportError:
    # Pillow is optional: without it the app still opens, image previews just show a hint.
    Image = ImageTk = None

# The site root: this file lives in tools/, the paths in the data are relative to the root
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
FILES = ["credits.json", "faq.json", "news.json", "wiki.json", "dradeck.json"]
TAB_LABELS = {"credits.json": "Team", "faq.json": "FAQ", "news.json": "News", "wiki.json": "Wiki", "dradeck.json": "Dradeck"}
TABLE_FILE = "dradeck.json"   # the table of all the Dranimae, imported by the wiki pages
# Files holding one flat list, with the key shown in the tree.
LIST_FILES = {"faq.json": "question"}

HINT = "Pick something on the left to edit it. Drag items to reorder them."

# System / fixed categories, always pinned to the bottom.
GUESTS_LABEL = "Guests"
UNCAT_LABEL = "Uncategorized"
OFF_CREDITS_LABEL = "Not in the credits"
NEWS_LABELS = {"announcement": "Announcements", "update": "Updates"}

BLOCK_NAMES = {"heading": "Heading", "paragraph": "Paragraph", "list": "Bullet list", "image": "Image",
               "gallery": "Gallery (images with captions)", "evolution": "Evolution (images in a row)",
               "table": "Table", "dradeck": "Dradeck table (SELECT ... FROM dradeck WHERE ...)"}
NEW_BLOCKS = {"heading": {"kind": "heading", "text": ""}, "paragraph": {"kind": "paragraph", "text": ""},
              "list": {"kind": "list", "items": []}, "image": {"kind": "image", "src": "", "alt": ""},
              "gallery": {"kind": "gallery", "images": []}, "evolution": {"kind": "evolution", "images": []},
              "table": {"kind": "table", "rows": [["Column 1", "Column 2"], ["", ""]]},
              "dradeck": {"kind": "dradeck", "query": ""}}

COLORS = {
    "bg": "#121212",
    "surface": "#1a1a1a",
    "field": "#1f1f1f",
    "fg": "#e4e4e4",
    "muted": "#8a8a8a",
    "accent": "#EF8D34",
    "accent_fg": "#1a1a1a",
    "danger": "#ef4444",
    "border": "#2a2a2a",
}


def make_dark_text(parent, **kwargs):
    """tk.Text is a classic widget (not themed by ttk.Style)."""
    return tk.Text(parent, bg=COLORS["field"], fg=COLORS["fg"], insertbackground=COLORS["fg"],
                   relief="flat", bd=0, highlightthickness=1,
                   highlightbackground=COLORS["border"], highlightcolor=COLORS["accent"], **kwargs)


def make_dark_listbox(parent, **kwargs):
    return tk.Listbox(parent, bg=COLORS["field"], fg=COLORS["fg"], relief="flat", bd=0,
                      highlightthickness=1, highlightbackground=COLORS["border"],
                      highlightcolor=COLORS["accent"], selectbackground="#2e2e2e",
                      selectforeground=COLORS["accent"], activestyle="none", **kwargs)


def optimize_json(obj):
    """Sorted keys, and no key written for an empty (None) value."""
    if isinstance(obj, dict):
        return OrderedDict(sorted((k, optimize_json(v)) for k, v in obj.items() if v is not None))
    elif isinstance(obj, list):
        return [optimize_json(item) for item in obj]
    return obj


class DranimaContentManager(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Dranima Content Manager - by Léo TOSKU (L-DEV)")
        self.geometry("1450x900")
        self.minsize(1000, 650)
        self.configure(bg=COLORS["bg"])
        try:
            self._icon = tk.PhotoImage(file=os.path.join(BASE_DIR, "images", "brand", "favicon.png"))
            self.iconphoto(True, self._icon)
        except Exception:
            pass

        self.data_store = {}
        self.current = None          # (fname, iid)
        self.unsaved = False
        self._drag = None
        self._drag_start = (0, 0)
        self._drag_hover = None
        self._drag_label = None
        self._pixel_icons = {}
        self._first_field = None
        self._status_msg = ""
        self.status_var = tk.StringVar(value="")

        # Undo/redo: snapshot the whole data_store. Rapid edits (typing) are
        # coalesced into one step via a short debounce so undo stays useful.
        self._undo, self._redo = [], []
        self._snapshot = None
        self._commit_job = None
        self._restoring = False
        self._history_limit = 200

        self.setup_styles()
        self.setup_ui()
        self.load_all()
        self._snapshot = copy.deepcopy(self.data_store)
        self.after_idle(self._maximize_window)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def _maximize_window(self):
        try:
            self.state("zoomed")
        except tk.TclError:
            width = max(self.winfo_screenwidth() - 80, self.winfo_reqwidth())
            height = max(self.winfo_screenheight() - 120, self.winfo_reqheight())
            self.geometry(f"{width}x{height}+20+20")

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(".", background=COLORS["bg"], foreground=COLORS["fg"], font=("Segoe UI", 10),
                        fieldbackground=COLORS["field"], bordercolor=COLORS["border"],
                        darkcolor=COLORS["bg"], lightcolor=COLORS["bg"], borderwidth=1,
                        focuscolor=COLORS["accent"])
        style.configure("TFrame", background=COLORS["bg"])
        style.configure("TLabel", background=COLORS["bg"], foreground=COLORS["fg"])
        style.configure("Muted.TLabel", foreground=COLORS["muted"])
        style.configure("Header.TLabel", font=("Segoe UI", 12, "bold"))
        style.configure("CardTitle.TLabel", font=("Segoe UI", 10, "bold"), foreground=COLORS["accent"])
        style.configure("Status.TLabel", font=("Segoe UI", 9), foreground=COLORS["muted"])
        style.configure("TButton", background="#2c2c2c", foreground=COLORS["fg"],
                        bordercolor="#3a3a3a", padding=(10, 6), relief="flat")
        style.map("TButton",
                  background=[("pressed", "#454545"), ("active", "#3a3a3a"), ("disabled", COLORS["surface"])],
                  foreground=[("disabled", COLORS["muted"])],
                  bordercolor=[("active", COLORS["accent"])])
        style.configure("Accent.TButton", background=COLORS["accent"], foreground=COLORS["accent_fg"],
                        bordercolor=COLORS["accent"])
        style.map("Accent.TButton", background=[("active", "#f6a352")], foreground=[("active", COLORS["accent_fg"])])
        style.configure("TEntry", fieldbackground=COLORS["field"], foreground=COLORS["fg"],
                        bordercolor=COLORS["border"], insertcolor=COLORS["fg"])
        style.configure("TCombobox", fieldbackground=COLORS["field"], background=COLORS["field"],
                        foreground=COLORS["fg"], arrowcolor=COLORS["fg"], bordercolor=COLORS["border"])
        style.map("TCombobox", fieldbackground=[("readonly", COLORS["field"])])
        style.configure("TCheckbutton", background=COLORS["bg"], foreground=COLORS["fg"])
        style.map("TCheckbutton", background=[("active", COLORS["bg"])])
        style.configure("TNotebook", background=COLORS["bg"], bordercolor=COLORS["border"])
        style.configure("TNotebook.Tab", background=COLORS["surface"], foreground=COLORS["muted"],
                        padding=[12, 6], bordercolor=COLORS["border"])
        style.map("TNotebook.Tab",
                  background=[("selected", COLORS["field"])],
                  foreground=[("selected", COLORS["accent"])])
        style.configure("Treeview", background=COLORS["field"], fieldbackground=COLORS["field"],
                        foreground=COLORS["fg"], bordercolor=COLORS["border"], rowheight=26, relief="flat")
        style.map("Treeview",
                  background=[("selected", "#2e2e2e")],
                  foreground=[("selected", COLORS["accent"])])
        style.configure("Card.TFrame", background=COLORS["bg"], bordercolor=COLORS["border"],
                        relief="solid", borderwidth=1)
        style.configure("TSeparator", background=COLORS["border"])
        style.configure("TPanedwindow", background=COLORS["bg"])
        for orient in ("Vertical", "Horizontal"):
            style.configure(f"{orient}.TScrollbar", background="#333333", darkcolor="#333333", lightcolor="#333333",
                            troughcolor=COLORS["bg"], bordercolor=COLORS["bg"], arrowcolor=COLORS["muted"], relief="flat")
            style.map(f"{orient}.TScrollbar", background=[("active", "#444444")])

    def setup_ui(self):
        root = ttk.Frame(self)
        root.pack(fill=tk.BOTH, expand=True)

        paned = ttk.PanedWindow(root, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        left = ttk.Frame(paned, width=320)
        paned.add(left, weight=0)

        self.file_tabs = ttk.Notebook(left)
        self.file_tabs.pack(fill=tk.BOTH, expand=True)
        self.trees = {}
        for fname in FILES:
            frame = ttk.Frame(self.file_tabs)
            self.file_tabs.add(frame, text=TAB_LABELS[fname])
            sb = ttk.Scrollbar(frame)
            sb.pack(side=tk.RIGHT, fill=tk.Y)
            tree = ttk.Treeview(frame, selectmode="browse", show="tree", yscrollcommand=sb.set)
            tree.pack(fill=tk.BOTH, expand=True, side=tk.LEFT)
            sb.config(command=tree.yview)
            tree.bind("<<TreeviewSelect>>", lambda e, f=fname: self.on_select(f))
            tree.bind("<ButtonPress-1>", lambda e, f=fname: self._dnd_press(e, f))
            tree.bind("<B1-Motion>", lambda e, f=fname: self._dnd_motion(e, f))
            tree.bind("<ButtonRelease-1>", lambda e, f=fname: self._dnd_release(e, f))
            tree.tag_configure("drop-target", foreground="#f6b17a")
            tree.tag_configure("drop-hover", background=COLORS["accent"], foreground=COLORS["accent_fg"])
            tree.tag_configure("drop-disabled", foreground=COLORS["muted"])
            tree.tag_configure("dragging", foreground="#fbbf24")
            self.trees[fname] = tree

        btns = ttk.Frame(left)
        btns.pack(fill=tk.X, pady=(6, 0))
        for index, (text, command, tip, style) in enumerate((
                ("New", self.create_item, "Add an item (Ctrl+N)", "TButton"),
                ("New category", self.create_category, "Add a category (Ctrl+Shift+N)", "TButton"),
                ("Delete", self.delete_item, "Delete the selected item (Del)", "TButton"),
                ("Save", self.save_all, "Save everything (Ctrl+S) · Undo: Ctrl+Z", "Accent.TButton"))):
            button = ttk.Button(btns, text=text, command=command, style=style)
            row, column = divmod(index, 2)
            button.grid(row=row, column=column, sticky="ew", padx=(0, 4) if column == 0 else 0, pady=(0, 4))
            self.tooltip(button, tip)
        btns.columnconfigure((0, 1), weight=1, uniform="buttons")

        right = ttk.Frame(paned)
        paned.add(right, weight=1)
        self.editor_tabbed = False
        self.editor_canvas = tk.Canvas(right, bg=COLORS["bg"], highlightthickness=0, bd=0)
        self.editor_scrollbar = ttk.Scrollbar(right, orient=tk.VERTICAL, command=self.editor_canvas.yview)
        self.editor_canvas.configure(yscrollcommand=self.editor_scrollbar.set)
        self.editor_scrollbar.pack(side=tk.RIGHT, fill=tk.Y, pady=10)
        self.editor_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(18, 12), pady=10)
        self.editor = ttk.Frame(self.editor_canvas)
        self._editor_window = self.editor_canvas.create_window((0, 0), window=self.editor, anchor=tk.NW)
        self.editor.bind("<Configure>", self._update_editor_scroll_region)
        self.editor_canvas.bind("<Configure>", self._resize_editor_content)
        self.editor_canvas.configure(yscrollincrement=20)
        self.bind_all("<MouseWheel>", self._scroll_editor, add="+")

        ttk.Separator(root, orient=tk.HORIZONTAL).pack(fill=tk.X)
        status = ttk.Frame(root)
        status.pack(fill=tk.X, padx=10, pady=4)
        ttk.Label(status, textvariable=self.status_var, style="Status.TLabel").pack(side=tk.LEFT)
        self.unsaved_label = ttk.Label(status, text="", style="Status.TLabel", foreground=COLORS["danger"])
        self.unsaved_label.pack(side=tk.RIGHT)

        # shortcuts — New/Delete only when the tree has focus (not while typing)
        self.bind("<Control-s>", lambda e: self.save_all())
        self.bind("<Control-n>", lambda e: self._tree_focused() and self.create_item())
        self.bind("<Control-N>", lambda e: self._tree_focused() and self.create_category())
        self.bind("<Delete>", lambda e: self._tree_focused() and self.delete_item())
        self.bind("<Escape>", lambda e: self._end_drag(self._current_fname()))
        # Undo/redo work everywhere, including while editing a field.
        for key, action in (("<Control-z>", self.undo), ("<Control-y>", self.redo), ("<Control-Z>", self.redo)):
            self.bind_all(key, lambda e, action=action: action() or "break")
        self.file_tabs.bind("<<NotebookTabChanged>>", lambda e: self._on_tab_change())

        self.clear_editor(HINT)

    def _tree_focused(self):
        w = self.focus_get()
        return w is not None and w.winfo_class() == "Treeview"

    def _update_editor_scroll_region(self, _event=None):
        self.editor_canvas.configure(scrollregion=self.editor_canvas.bbox("all"))

    def _resize_editor_content(self, _event=None):
        """Tabbed editors fill the panel and scroll inside each tab; the others grow with their content."""
        canvas = self.editor_canvas
        canvas.itemconfigure(self._editor_window, width=canvas.winfo_width(),
                             height=canvas.winfo_height() if self.editor_tabbed else 0)

    @staticmethod
    def _scroller_of(widget):
        while widget is not None and not isinstance(widget, tk.Canvas):
            widget = widget.master
        return widget

    def _scroll_editor(self, event):
        widget = event.widget
        if isinstance(widget, str) or widget.winfo_class() in ("Text", "Listbox"):
            return   # a string is a Tk-internal popup; text fields and lists scroll themselves
        canvas = self._scroller_of(widget)
        if canvas is not None and str(canvas).startswith(str(self.editor_canvas)):
            canvas.yview_scroll(int(-event.delta / 40), "units")

    def _on_tab_change(self):
        self.current = None
        self.clear_editor(HINT)

    def _current_fname(self):
        return FILES[self.file_tabs.index(self.file_tabs.select())]

    def load_all(self):
        try:
            for fname in FILES:
                path = os.path.join(DATA_DIR, fname)
                if os.path.exists(path):
                    with open(path, "r", encoding="utf-8") as f:
                        self.data_store[fname] = json.load(f)
                else:
                    self.data_store[fname] = [] if fname in LIST_FILES else {}
            table = self.data_store[TABLE_FILE]
            table.setdefault("columns", [])
            table.setdefault("rows", [])
            credits = self.data_store["credits.json"]
            credits.setdefault("team", [])
            credits.setdefault("categories", [])
            credits.setdefault("guests", [])
            for category in NEWS_LABELS:
                self.data_store["news.json"].setdefault(category, [])
            wiki = self.data_store["wiki.json"]
            wiki.setdefault("categories", [])
            wiki.setdefault("entries", [])
            for fname in FILES:
                self.refresh_tree(fname)
        except Exception as e:
            messagebox.showerror("Load error", str(e))

    def save_all(self):
        try:
            # Write everything aside first: a failed write must not damage the live files.
            paths = [os.path.join(DATA_DIR, fname) for fname in self.data_store]
            for path, content in zip(paths, self.data_store.values()):
                with open(path + ".tmp", "w", encoding="utf-8") as f:
                    json.dump(optimize_json(content), f, indent=2, ensure_ascii=False)
            for path in paths:
                os.replace(path + ".tmp", path)
            self.unsaved = False
            self.unsaved_label.config(text="")
            self.set_status("Saved")
        except Exception as e:
            messagebox.showerror("Save error", str(e))

    def mark_unsaved(self):
        self.unsaved = True
        self.unsaved_label.config(text="● Unsaved")
        self._touch_history()

    def _touch_history(self):
        """Debounce a history commit so a burst of edits collapses into one step."""
        if self._restoring or self._snapshot is None:
            return
        if self._commit_job is not None:
            self.after_cancel(self._commit_job)
        self._commit_job = self.after(500, self._commit_history)

    def _commit_history(self):
        self._commit_job = None
        if self._snapshot is None:
            return
        if self.data_store != self._snapshot:
            self._undo.append(self._snapshot)
            del self._undo[:-self._history_limit]
            self._redo.clear()
            self._snapshot = copy.deepcopy(self.data_store)

    def _flush_history(self):
        if self._commit_job is not None:
            self.after_cancel(self._commit_job)
            self._commit_job = None
        self._commit_history()

    def undo(self):
        self._flush_history()
        if not self._undo:
            self.set_status("Nothing to undo")
            return
        self._redo.append(copy.deepcopy(self.data_store))
        self._apply_state(self._undo.pop())
        self.set_status("Undo")

    def redo(self):
        self._flush_history()
        if not self._redo:
            self.set_status("Nothing to redo")
            return
        self._undo.append(copy.deepcopy(self.data_store))
        self._apply_state(self._redo.pop())
        self.set_status("Redo")

    def _apply_state(self, state):
        """Replace the data and rebuild every view; editors hold stale object refs."""
        self._restoring = True
        try:
            self.data_store = copy.deepcopy(state)
            self._snapshot = copy.deepcopy(state)
            self.current = None
            for fname in FILES:
                self.refresh_tree(fname)
            self.clear_editor(HINT)
            self.unsaved = True
            self.unsaved_label.config(text="● Unsaved")
        finally:
            self._restoring = False

    def set_status(self, msg):
        self._status_msg = msg
        self.status_var.set(msg)
        self.after(4000, lambda m=msg: self.status_var.set("") if self._status_msg == m else None)

    def _iter_iids(self, tree, parent=""):
        for iid in tree.get_children(parent):
            yield iid
            yield from self._iter_iids(tree, iid)

    def refresh_tree(self, fname):
        tree = self.trees[fname]
        open_state = {iid: tree.item(iid, "open") for iid in self._iter_iids(tree)}
        tree.delete(*tree.get_children())
        data = self.data_store[fname]

        if fname == "credits.json":
            team = {t.get("id"): t for t in data["team"]}
            for ci, cat in enumerate(data["categories"]):
                node = tree.insert("", "end", iid=f"cat_{ci}", text=cat.get("title", ""), open=True)
                for mi, m in enumerate(cat.get("members", [])):
                    name = team.get(m.get("id"), {}).get("name", m.get("id", ""))
                    tree.insert(node, "end", iid=f"mem_{ci}_{mi}", text=name)
            listed = {m.get("id") for cat in data["categories"] for m in cat.get("members", [])}
            off = [ti for ti, person in enumerate(data["team"]) if person.get("id") not in listed]
            if off:
                node = tree.insert("", "end", iid="offcredits", text=OFF_CREDITS_LABEL, open=True)
                for ti in off:
                    tree.insert(node, "end", iid=f"person_{ti}", text=data["team"][ti].get("name", ""))
            gnode = tree.insert("", "end", iid="guests", text=GUESTS_LABEL, open=True)
            for gi, g in enumerate(data["guests"]):
                tree.insert(gnode, "end", iid=f"guest_{gi}", text=g.get("name", ""))

        elif fname == "wiki.json":
            entries = data["entries"]
            for cat in data["categories"]:
                node = tree.insert("", "end", iid=f"wcat_{cat.get('id', '')}", text=cat.get("name", ""), open=False)
                for ei, e in enumerate(entries):
                    if e.get("category") == cat.get("id"):
                        tree.insert(node, "end", iid=f"ent_{ei}", text=e.get("name", ""))
            orphans = [ei for ei, e in enumerate(entries) if not e.get("category")]
            if orphans:
                node = tree.insert("", "end", iid="uncat", text=UNCAT_LABEL, open=False)
                for ei in orphans:
                    tree.insert(node, "end", iid=f"ent_{ei}", text=entries[ei].get("name", ""))

        elif fname == TABLE_FILE:
            node = tree.insert("", "end", iid="dcols", text="Columns", open=False)
            for i, column in enumerate(data["columns"]):
                tree.insert(node, "end", iid=f"col_{i}", text=column.get("title") or "(untitled)")
            node = tree.insert("", "end", iid="drows", text="Dranimae", open=True)
            names = {e.get("id"): e.get("name") for e in self.data_store["wiki.json"].get("entries", [])}
            for i, row in enumerate(data["rows"]):
                tree.insert(node, "end", iid=f"row_{i}", text=names.get(row.get("id")) or row.get("id") or "(untitled)")

        elif fname in LIST_FILES:
            for i, item in enumerate(data):
                tree.insert("", "end", iid=f"item_{i}", text=item.get(LIST_FILES[fname], "") or "(untitled)")

        elif fname == "news.json":
            for category in ("announcement", "update"):
                node = tree.insert("", "end", iid=f"news_{category}", text=NEWS_LABELS[category], open=True)
                for i, item in enumerate(data.get(category, [])):
                    tree.insert(node, "end", iid=f"news_{category}_{i}", text=item.get("title", "") or "(untitled)")

        for iid, is_open in open_state.items():
            if tree.exists(iid):
                tree.item(iid, open=is_open)

    def _select(self, fname, iid):
        tree = self.trees[fname]
        if tree.exists(iid):
            tree.see(iid)
            tree.selection_set(iid)

    def on_select(self, fname):
        tree = self.trees[fname]
        sel = tree.selection()
        if not sel:
            return
        iid = sel[0]
        self.current = (fname, iid)
        self.clear_editor()

        if fname == "credits.json":
            if iid.startswith("mem_"):
                ci, mi = map(int, iid[4:].split("_"))
                membership = self.data_store["credits.json"]["categories"][ci]["members"][mi]
                self.edit_person(membership.get("id"), membership, iid)
            elif iid.startswith("person_"):
                self.edit_person(self.data_store["credits.json"]["team"][int(iid[7:])].get("id"), None, iid)
            elif iid.startswith("guest_"):
                self.edit_guest(int(iid[6:]), iid)
            elif iid.startswith("cat_"):
                self.edit_credits_category(int(iid[4:]), iid)
            else:
                self.clear_editor("Guests — New adds a guest here")
        elif fname == "wiki.json":
            if iid.startswith("ent_"):
                self.edit_wiki_entry(int(iid[4:]), iid)
            elif iid.startswith("wcat_"):
                self.edit_wiki_category(iid[5:], iid)
            else:
                self.clear_editor("Uncategorized entries")
        elif fname == TABLE_FILE:
            if iid.startswith("row_"):
                self.edit_dradeck_row(int(iid[4:]), iid)
            elif iid.startswith("col_"):
                self.edit_dradeck_column(int(iid[4:]), iid)
            else:
                self.clear_editor("The table of all the Dranimae: the wiki pages import it. New adds a Dranima (or a column under Columns)")
        elif fname == "faq.json":
            self.edit_faq(int(iid[5:]), iid)
        elif fname == "news.json" and iid.startswith("news_"):
            parts = iid.split("_", 2)
            if len(parts) == 3:
                self.edit_news(parts[1], int(parts[2]), iid)
            else:
                self.clear_editor("Select an article or use New to add one to this category")

    def clear_editor(self, hint=None):
        for w in self.editor.winfo_children():
            w.destroy()
        self.editor_tabbed = False
        if not self.editor_scrollbar.winfo_ismapped():
            self.editor_scrollbar.pack(side=tk.RIGHT, fill=tk.Y, pady=10, before=self.editor_canvas)
        self._resize_editor_content()
        self.editor_canvas.yview_moveto(0)
        self._first_field = None
        if hint:
            ttk.Label(self.editor, text=hint, style="Muted.TLabel").pack(pady=30)

    # form helpers — every field applies instantly (no save buttons, no popups)
    def _header(self, text):
        ttk.Label(self.editor, text=text, style="Header.TLabel").pack(anchor=tk.W, pady=(0, 16))

    def _focus_new_block(self, widget):
        """Reveal a just-added block and place the cursor in its first input."""
        try:
            canvas = self._scroller_of(widget)
            canvas.update_idletasks()
            widget.focus_set()
            body = canvas.nametowidget(canvas.itemcget(canvas.find_all()[0], "window"))
            bbox = canvas.bbox("all")
            if bbox:
                offset = widget.winfo_rooty() - body.winfo_rooty()
                canvas.yview_moveto(max(0.0, (offset - 40) / max(bbox[3], 1)))
        except tk.TclError:
            pass

    def _editor_notebook(self, *names):
        """Tabs under the header. The tab strip stays in place and each tab scrolls on its own."""
        self.editor_tabbed = True
        self.editor_scrollbar.pack_forget()
        self._resize_editor_content()
        notebook = ttk.Notebook(self.editor)
        notebook.pack(fill=tk.BOTH, expand=True)
        bodies = []
        for name in names:
            tab = ttk.Frame(notebook)
            notebook.add(tab, text=name)
            slot = ttk.Frame(tab)
            slot.pack(side=tk.TOP, fill=tk.X)
            scrollbar = ttk.Scrollbar(tab, orient=tk.VERTICAL)
            scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
            canvas = tk.Canvas(tab, bg=COLORS["bg"], highlightthickness=0, bd=0, width=1, height=1,
                               yscrollincrement=20, yscrollcommand=scrollbar.set)
            scrollbar.configure(command=canvas.yview)
            canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            body = ttk.Frame(canvas, padding=(4, 14, 6, 4))
            body.add_bar_slot = slot
            window = canvas.create_window((0, 0), window=body, anchor=tk.NW)
            body.bind("<Configure>", lambda e, canvas=canvas: canvas.configure(scrollregion=canvas.bbox("all")))
            canvas.bind("<Configure>", lambda e, canvas=canvas, window=window: canvas.itemconfigure(window, width=e.width))
            bodies.append(body)
        return [notebook] + bodies

    def _add_bar_in_tab(self, widget):
        """The Add bar at the top of the tab holding this widget, built the first time a tab needs it."""
        while not hasattr(widget, "add_bar_slot"):
            widget = widget.master
        slot = widget.add_bar_slot
        if not slot.winfo_children():
            bar = ttk.Frame(slot, padding=(4, 10, 6, 0))
            bar.pack(fill=tk.X)
            ttk.Label(bar, text="Add", style="Muted.TLabel").pack(side=tk.LEFT, padx=(0, 8))
            for kind, name in BLOCK_NAMES.items():
                button = ttk.Button(bar, image=self.pixel_icon(kind), command=lambda k=kind: slot.add_block(k))
                button.pack(side=tk.LEFT, padx=(0, 6))
                self.tooltip(button, "Add " + name[0].lower() + name[1:])
        return slot

    def field(self, parent, label, value, setter, browse=False):
        ttk.Label(parent, text=label, style="Muted.TLabel").pack(anchor=tk.W, pady=(0, 3))
        wrap = ttk.Frame(parent)
        wrap.pack(fill=tk.X, pady=(0, 12))
        var = tk.StringVar(value=value or "")
        ent = ttk.Entry(wrap, textvariable=var)
        ent.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=3)
        if browse:
            browse_button = ttk.Button(wrap, image=self.pixel_icon("browse"), command=lambda: self._browse(var))
            browse_button.pack(side=tk.LEFT, padx=(6, 0))
            self.tooltip(browse_button, "Choose a picture")
        var.trace_add("write", lambda *a: (setter(var.get().strip()), self.mark_unsaved()))
        if browse:
            preview = ttk.Label(parent, style="Muted.TLabel")
            preview.pack(anchor=tk.W, pady=(0, 12))
            var.trace_add("write", lambda *a: self._update_image_preview(preview, var.get()))
            self._update_image_preview(preview, var.get())
        if self._first_field is None:
            self._first_field = ent
        return ent

    def text_field(self, parent, label, value, setter, height=6, expand=False):
        ttk.Label(parent, text=label, style="Muted.TLabel").pack(anchor=tk.W, pady=(0, 3))
        txt = make_dark_text(parent, height=height, width=1, font=("Segoe UI", 10), wrap=tk.WORD,
                             padx=8, pady=6)
        txt.insert("1.0", value or "")
        txt.edit_modified(False)

        def on_mod(_e):
            if txt.edit_modified():
                setter(txt.get("1.0", "end-1c").strip())
                self.mark_unsaved()
                txt.edit_modified(False)

        txt.bind("<<Modified>>", on_mod)
        txt.pack(fill=tk.BOTH if expand else tk.X, expand=expand, pady=(0, 12))
        if self._first_field is None:
            self._first_field = txt
        return txt

    def html_field(self, parent, label, value, setter, height=8, expand=False):
        """Offer common content blocks without hiding the original HTML escape hatch."""
        if label:
            ttk.Label(parent, text=label, style="Muted.TLabel").pack(anchor=tk.W, pady=(0, 3))
        easy = ttk.Frame(parent)
        easy.pack(fill=tk.BOTH if expand else tk.X, expand=expand, pady=(0, 12))
        blocks = self._html_to_blocks(value or "")
        focus_last = [False]   # set when a freshly added block should grab focus

        def save_blocks():
            setter(self._blocks_to_html(blocks) or None)
            self.mark_unsaved()

        canvas = self._scroller_of(easy)

        def save_and_redraw():
            top = canvas.yview()[0]
            save_blocks()
            render_easy()
            canvas.update_idletasks()
            canvas.yview_moveto(top)

        def add_block(kind):
            blocks.append(copy.deepcopy(NEW_BLOCKS[kind]))
            focus_last[0] = True
            save_and_redraw()

        def swap(i, j):
            if 0 <= i < len(blocks) and 0 <= j < len(blocks):
                blocks[i], blocks[j] = blocks[j], blocks[i]
                save_and_redraw()

        def remove_at(i):
            del blocks[i]
            save_and_redraw()

        slot = self._add_bar_in_tab(parent)

        def use_this_field(_event=None):
            slot.add_block = add_block

        # the Add bar of the tab adds to the content under the mouse, or to the last one opened
        use_this_field()
        easy.bind("<Enter>", use_this_field)

        def render_easy():
            for widget in easy.winfo_children():
                widget.destroy()

            if not blocks:
                ttk.Label(easy, text="Empty. Add a first block with the buttons at the top.",
                          style="Muted.TLabel").pack(anchor=tk.W, pady=(4, 0))
                return

            last = len(blocks) - 1
            for index, block in enumerate(blocks):
                card = ttk.Frame(easy, style="Card.TFrame", padding=(16, 12, 16, 14))
                card.pack(fill=tk.X, pady=(0, 12))

                head = ttk.Frame(card)
                head.pack(fill=tk.X, pady=(0, 10))
                head.columnconfigure(0, weight=1)
                title = BLOCK_NAMES.get(block["kind"], "HTML").split(" (")[0]
                ttk.Label(head, text=title, style="CardTitle.TLabel").grid(row=0, column=0, sticky="w")
                for column, (icon, tip, command, shown) in enumerate((
                        ("up", "Move up", lambda i=index: swap(i, i - 1), index > 0),
                        ("down", "Move down", lambda i=index: swap(i, i + 1), index < last),
                        ("remove", "Remove this block", lambda i=index: remove_at(i), True)), start=1):
                    head.columnconfigure(column, minsize=44)
                    if shown:
                        button = ttk.Button(head, image=self.pixel_icon(icon), command=command)
                        button.grid(row=0, column=column, padx=(4, 0))
                        self.tooltip(button, tip)

                first_input = None
                if block["kind"] == "paragraph":
                    first_input = self.text_field(card, "Text", block["text"],
                                    lambda text, b=block: (b.update(text=text), save_blocks()), height=4)
                elif block["kind"] == "list":
                    first_input = self.text_field(card, "One item per line", "\n".join(block["items"]),
                                    lambda text, b=block: (b.update(items=[line for line in text.splitlines() if line]),
                                                           save_blocks()), height=5)
                elif block["kind"] == "image":
                    first_input = self.field(card, "Picture", block["src"],
                               lambda text, b=block: (b.update(src=text), save_blocks()), browse=True)
                    self.field(card, "What the picture shows (for blind visitors)", block["alt"],
                               lambda text, b=block: (b.update(alt=text), save_blocks()))
                elif block["kind"] == "table":
                    rows_text = "\n".join(" | ".join(cell for cell in row) for row in block.get("rows", []))
                    first_input = self.text_field(card, "One row per line, cells separated by |", rows_text,
                                    lambda text, b=block: (b.update(rows=[[c.strip() for c in line.split("|")]
                                                                          for line in text.splitlines() if line.strip()]),
                                                           save_blocks()), height=5)
                    ttk.Label(card, text="The first row is the header. {earth} at the start of a cell colors it like a type, "
                                         "<br> goes to the next line.", style="Muted.TLabel", wraplength=640,
                              justify=tk.LEFT).pack(anchor=tk.W)
                elif block["kind"] == "heading":
                    first_input = self.field(card, "Heading", block["text"],
                               lambda text, b=block: (b.update(text=text), save_blocks()))
                elif block["kind"] in ("evolution", "gallery"):
                    # file | name, and for a gallery an optional description when it differs from the name
                    lines = "\n".join(" | ".join([img["src"], img.get("name", "")] + ([img["alt"]] if img.get("alt") else [])).rstrip(" |")
                                      for img in block["images"])
                    strip = ttk.Frame(card)

                    def show_strip(b=block, strip=strip):
                        for child in strip.winfo_children():
                            child.destroy()
                        if Image is None and b["images"]:
                            ttk.Label(strip, text="Install Pillow (py -m pip install pillow) to see the images side by side",
                                      style="Muted.TLabel").pack(anchor=tk.W)
                            return
                        for img in b["images"]:
                            label = ttk.Label(strip, anchor=tk.CENTER)
                            label.pack(side=tk.LEFT, padx=(0, 8))
                            self._update_image_preview(label, img["src"], (120, 120))
                            if img.get("name"):
                                label.configure(text=img["name"], compound=tk.TOP)

                    def set_images(text, b=block):
                        images = []
                        for line in text.splitlines():
                            if line.strip():
                                parts = [part.strip() for part in line.split("|", 2)]
                                src, name, alt = parts + [""] * (3 - len(parts))
                                images.append({"src": src, "name": name, "alt": alt})
                        b["images"] = images
                        save_blocks()
                        show_strip()

                    first_input = self.text_field(card, "One picture per line: file | name" + (" | description (optional)"
                                                  if block["kind"] == "gallery" else ""), lines, set_images, height=4)
                    strip.pack(anchor=tk.W, pady=(6, 6))
                    show_strip()
                elif block["kind"] == "dradeck":
                    refresh = []
                    first_input = self.field(card, "Which rows and columns (empty = the whole table)", block["query"],
                               lambda text, b=block, refresh=refresh: (b.update(query=text), save_blocks(),
                                                                       [show() for show in refresh]))
                    ttk.Label(card, text="Example: SELECT hex, dranima, type FROM dradeck WHERE type = @earth",
                              style="Muted.TLabel").pack(anchor=tk.W)
                    preview = ttk.Label(card, style="Muted.TLabel", justify=tk.LEFT, font=("Consolas", 9))
                    preview.pack(anchor=tk.W, pady=(8, 0))
                    refresh.append(lambda b=block, preview=preview: preview.configure(text=self._dradeck_preview(b["query"])))
                    refresh[0]()
                else:
                    first_input = self.text_field(card, "HTML", block["html"],
                                    lambda text, b=block: (b.update(html=text), save_blocks()), height=4)

                if index == last and focus_last[0] and first_input is not None:
                    focus_last[0] = False
                    self.after(60, lambda w=first_input: self._focus_new_block(w))

        render_easy()
        return easy

    def _dradeck_preview(self, query):
        """What a Dradeck block shows, in words. Same reading as dradeckTable in scripts/entry-page.js."""
        table = self.data_store.get(TABLE_FILE) or {}
        columns = [dict(c, key=c.get("key") or c.get("title")) for c in table.get("columns", [])]
        every = [{"title": "Hex", "key": "number"}, {"title": "Dranima", "key": "id"}] + columns

        def squash(text):
            return re.sub(r"[^a-z0-9]", "", str(text or "").lower())

        def find(name):
            return next((c for c in every if squash(name) in (squash(c["title"]), squash(c["key"]))), None)

        def ids(text):
            return [a or b for a, b in re.findall(r"@\{([\w-]+)\}|@([\w-]+)", text or "")]

        match = re.match(r"^select\s+(.*?)(?:\s+from\s+\w+)?(?:\s+where\s+(.*))?$", query.strip(), re.I | re.S)
        if match:
            select, where = match.group(1), match.group(2) or ""
        else:
            select, where = None, re.sub(r"^where\s+", "", query.strip(), flags=re.I)
        if select and select.strip() != "*":
            shown = [c for c in map(find, select.split(",")) if c]
        else:
            shown = columns

        def cell(row, name):
            if squash(name) == "page":   # the text of the Dranima's wiki page
                entry = next((e for e in self.data_store["wiki.json"]["entries"] if e.get("id") == row.get("id")), {})
                text = " ".join([entry.get("intro") or ""] + [s.get("content") or "" for s in entry.get("sections") or []])
                return re.sub(r'<div class="dradeck">.*?</div>|<td[^>]*class="type-[^"]*"[^>]*>.*?</td>', "", text, flags=re.S)
            column = find(name)
            return " ".join("@{%s}" % row.get("id") if c["key"] == "id" else str(row.get(c["key"]) or "")
                            for c in ([column] if column else every))

        def keeps(row, condition):
            name, negate, value = re.match(r"^(?:(.*?)\s*(!)?=\s*)?(.*)$", condition.strip(), re.S).groups()
            text = cell(row, name or "")
            hit = all(i in ids(text) for i in ids(value)) if ids(value) else value.lower() in text.lower()
            return not hit if negate else hit

        conditions = [c for c in re.split(r"\s+and\s+", where, flags=re.I) if c.strip()]
        names = {e.get("id"): e.get("name") for e in self.data_store["wiki.json"]["entries"]}
        rows = [names.get(r.get("id"), r.get("id")) for r in table.get("rows", []) if all(keeps(r, c) for c in conditions)]
        if not rows or not shown:
            return "Shows nothing yet"
        return "Shows %d row%s: %s\nColumns: %s" % (len(rows), "s" * (len(rows) > 1), ", ".join(rows),
                                                   ", ".join(c["title"] for c in shown))

    # Pixel icons of the blocks: one character per pixel, # = orange, + = cream, anything else is transparent
    PIXEL_ICONS = {
        "paragraph": ["            ", " ########## ", "            ", " ########## ", "            ",
                      " ########## ", "            ", " ######     ", "            ", "            "],
        "list": ["            ", " ##  ###### ", " ##         ", "            ", " ##  ###### ", " ##         ",
                 "            ", " ##  ###### ", " ##         ", "            "],
        "heading": ["            ", " ###    ### ", "  #      #  ", "  #      #  ", "  ########  ", "  #      #  ",
                    "  #      #  ", " ###    ### ", "            ", "            "],
        "gallery": ["#####  #####", "#+++#  #+++#", "#++##  ##++#", "#####  #####", "            ",
                    "#####  #####", "#+++#  #+++#", "#++##  ##++#", "#####  #####", "            "],
        "up": ["     ##     ", "    ####    ", "   ######   ", "  ########  ", "     ##     ", "     ##     ",
               "     ##     ", "     ##     ", "            ", "            "],
        "down": ["     ##     ", "     ##     ", "     ##     ", "     ##     ", "  ########  ", "   ######   ",
                 "    ####    ", "     ##     ", "            ", "            "],
        "remove": ["##        ##", " ##      ## ", "  ##    ##  ", "   ##  ##   ", "    ####    ", "    ####    ",
                   "   ##  ##   ", "  ##    ##  ", " ##      ## ", "##        ##"],
        "browse": ["            ", " ####       ", "############", "#++++++++++#", "#++++++++++#", "#++++++++++#",
                   "#++++++++++#", "############", "            ", "            "],
        "image": ["############", "#++++++++++#", "#++++++##++#", "#++++++##++#", "#++++++++++#", "#++#+++++++#",
                  "#+###++#+++#", "#######+#++#", "############", "            "],
        "table": ["############", "#++++#+++++#", "############", "#    #     #", "############", "#    #     #",
                  "############", "#    #     #", "############", "            "],
    }

    def tooltip(self, widget, text):
        """A small label under the widget while the mouse is over it."""
        tip = []

        def show(_event):
            window = tk.Toplevel(widget)
            window.wm_overrideredirect(True)
            window.wm_geometry("+%d+%d" % (widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height() + 4))
            tk.Label(window, text=text, background="#2b2b2b", foreground="#f2f2f2", relief="solid", borderwidth=1,
                     padx=6, pady=2).pack()
            tip.append(window)

        def hide(_event):
            while tip:
                tip.pop().destroy()

        widget.bind("<Enter>", show, add="+")
        widget.bind("<Leave>", hide, add="+")
        widget.bind("<Destroy>", hide, add="+")

    FILE_ICONS = {"dradeck": "images/wiki/dradeck/icon.png", "evolution": "images/wiki/vinny/icon.png"}

    def pixel_icon(self, kind, scale=2):
        cache = self._pixel_icons
        if kind in self.FILE_ICONS and kind not in cache:   # pixel art the site already has, at 24 px
            image = tk.PhotoImage(file=os.path.join(BASE_DIR, *self.FILE_ICONS[kind].split("/")))
            image = image.zoom(24).subsample(image.width())
            # one color for every icon: the pixels of the picture become shades of the site's orange
            for x in range(image.width()):
                for y in range(image.height()):
                    if not image.transparency_get(x, y):
                        r, g, b = image.get(x, y)
                        light = (0.3 * r + 0.59 * g + 0.11 * b) / 255
                        image.put("#%02x%02x%02x" % (int(0x7a + (0xff - 0x7a) * light), int(0x46 + (0xd6 - 0x46) * light ** 1.5),
                                                      int(0x00 + 0xa0 * light ** 3)), to=(x, y))
            cache[kind] = image
        elif kind not in cache:
            rows = self.PIXEL_ICONS[kind]
            image = tk.PhotoImage(width=len(rows[0]) * scale, height=len(rows) * scale)
            for y, line in enumerate(rows):
                for x, char in enumerate(line):
                    if char in "#+":
                        image.put("#de8400" if char == "#" else "#fff1d6",
                                  to=(x * scale, y * scale, (x + 1) * scale, (y + 1) * scale))
            cache[kind] = image
        return cache[kind]

    # A table cell starts with {earth} for a type and/or {#ffd9a8} for a color, then its text
    CELL_TAG = re.compile(r"^\s*\{(#[0-9a-fA-F]{3,8}|[a-z][\w-]*)\}\s*")

    @staticmethod
    def _cell_to_html(tag, cell):
        # Two types in one cell, each starting with its {type}, share the cell side by side
        segments = re.split(r"(?<!@)(?=\{[a-z][\w-]*\})", cell.strip())
        segments = [s for s in segments if s.strip()]
        if len(segments) > 1 and all(DranimaContentManager.CELL_TAG.match(s) and not s.lstrip().startswith("{#")
                                     for s in segments):
            spans = "".join(DranimaContentManager._cell_to_html("span", s) for s in segments)
            return "<{0} class=\"types\">{1}</{0}>".format(tag, spans)
        classes, styles = "", ""
        while True:
            match = DranimaContentManager.CELL_TAG.match(cell)
            if not match:
                break
            cell = cell[match.end():]
            if match.group(1).startswith("#"):
                styles = ' style="background:{}"'.format(match.group(1))
            else:
                classes = ' class="type-{}"'.format(match.group(1))
        return "<{0}{1}{2}>{3}</{0}>".format(tag, classes, styles, escape(cell.strip()).replace("&lt;br&gt;", "<br>"))

    @staticmethod
    def _html_to_cell(attrs, inner):
        if re.search(r"class=[\"']types[\"']", attrs):
            spans = re.findall(r"<span\b([^>]*)>(.*?)</span>", inner, re.I | re.S)
            return " ".join(DranimaContentManager._html_to_cell(a, i) for a, i in spans)
        prefix = ""
        type_id = re.search(r"class=[\"']type-([\w-]+)[\"']", attrs)
        color = re.search(r"style=[\"']background:\s*(#[0-9a-fA-F]{3,8})[\"']", attrs)
        if type_id:
            prefix += "{" + type_id.group(1) + "}"
        if color:
            prefix += "{" + color.group(1) + "}"
        inner = re.sub(r"<br\s*/?>", "\0", inner, flags=re.I)
        return (prefix + " " if prefix else "") + unescape(re.sub(r"<[^>]+>", "", inner)).strip().replace("\0", "<br>")

    @staticmethod
    def _html_to_blocks(html_value):
        def normalize(html):
            return re.sub(r"\s+|/(?=>)", "", unescape(html))

        def keep_if_lossless(chunk, parsed):
            """Markup the easy editor cannot express (links, bold, classes...) stays a raw block."""
            if normalize(DranimaContentManager._blocks_to_html(parsed)) == normalize(chunk):
                return parsed
            return [{"kind": "raw", "html": chunk}]

        pattern = re.compile(r"(<ul\b[^>]*>.*?</ul>|<div\b[^>]*class=[\"'][^\"']*news-update-images[^\"']*[\"'][^>]*>.*?</div>|<div class=\"dradeck\">.*?</div>|<div class=\"(?:evolution|gallery)-images\">.*?</div>|<h3>.*?</h3>|<p\b[^>]*>.*?</p>|<table\b[^>]*>.*?</table>)", re.I | re.S)
        blocks = []
        position = 0
        for match in pattern.finditer(html_value):
            plain = html_value[position:match.start()].strip()
            if plain:
                blocks.append({"kind": "raw", "html": plain})
            chunk = match.group(0)
            lower = chunk.lower()
            parsed = []
            if lower.startswith("<p"):
                text = re.sub(r"<br\s*/?>\n?", "\n", re.sub(r"^<p\b[^>]*>|</p>$", "", chunk, flags=re.I)).strip()
                parsed.append({"kind": "paragraph", "text": unescape(re.sub(r"<[^>]+>", "", text))})
            elif lower.startswith("<ul"):
                items = [unescape(re.sub(r"<[^>]+>", "", item)).strip()
                         for item in re.findall(r"<li\b[^>]*>(.*?)</li>", chunk, re.I | re.S)]
                parsed.append({"kind": "list", "items": items})
            elif lower.startswith("<h3>"):
                parsed.append({"kind": "heading", "text": unescape(chunk[4:-5]).strip()})
            elif lower.startswith(('<div class="evolution-images">', '<div class="gallery-images">')):
                images = []
                for src, alt, caption in re.findall(r"<img\b[^>]*src=[\"']([^\"']+)[\"'][^>]*alt=[\"']([^\"']*)[\"'][^>]*>"
                                                    r"(?:\s*<figcaption>(.*?)</figcaption>)?", chunk, re.I | re.S):
                    name = unescape(caption if "gallery" in lower[:30] else alt)
                    images.append({"src": unescape(src), "name": name, "alt": unescape(alt) if unescape(alt) != name else ""})
                parsed.append({"kind": "evolution" if "evolution" in lower[:30] else "gallery", "images": images})
            elif lower.startswith('<div class="dradeck">'):
                parsed.append({"kind": "dradeck", "query": unescape(chunk[len('<div class="dradeck">'):-len("</div>")])})
            elif "news-update-images" in lower:
                images = re.findall(r"<img\b[^>]*src=[\"']([^\"']+)[\"'][^>]*>", chunk, re.I | re.S)
                alt_values = re.findall(r"<img\b[^>]*alt=[\"']([^\"']*)[\"'][^>]*>", chunk, re.I | re.S)
                for index, src in enumerate(images):
                    parsed.append({"kind": "image", "src": unescape(src),
                                   "alt": unescape(alt_values[index]) if index < len(alt_values) else ""})
            elif lower.startswith("<table"):
                rows = []
                for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", chunk, re.I | re.S):
                    cells = [DranimaContentManager._html_to_cell(attrs, cell)
                             for attrs, cell in re.findall(r"<t[hd]\b([^>]*)>(.*?)</t[hd]>", tr, re.I | re.S)]
                    if cells:
                        rows.append(cells)
                parsed.append({"kind": "table", "rows": rows})
            blocks.extend(keep_if_lossless(chunk, parsed))
            position = match.end()
        plain = html_value[position:].strip()
        if plain:
            blocks.append({"kind": "raw", "html": plain} if "<" in plain
                          else {"kind": "paragraph", "text": unescape(plain)})
        return blocks or [{"kind": "paragraph", "text": ""}]

    @staticmethod
    def _blocks_to_html(blocks):
        output = []
        i = 0
        while i < len(blocks):
            block = blocks[i]
            if block["kind"] == "paragraph":
                text = escape(block["text"]).replace("\n", "<br>\n")
                if text:
                    output.append(f"<p>{text}</p>")
                i += 1
            elif block["kind"] == "list":
                items = [f"  <li>{escape(item)}</li>" for item in block["items"] if item]
                if items:
                    output.append("<ul>\n" + "\n".join(items) + "\n</ul>")
                i += 1
            elif block["kind"] == "image":
                # Consecutive image blocks share one .news-update-images div so the
                # site renders them as a single side-by-side gallery, not separated.
                imgs = []
                while i < len(blocks) and blocks[i]["kind"] == "image":
                    src = blocks[i].get("src")
                    if src:
                        imgs.append('  <img src="{}" alt="{}" />'.format(
                            escape(src, quote=True), escape(blocks[i].get("alt", ""), quote=True)))
                    i += 1
                if imgs:
                    output.append('<div class="news-update-images">\n' + "\n".join(imgs) + "\n</div>")
            elif block["kind"] == "table":
                rows = block.get("rows", [])
                if any(any(cell for cell in row) for row in rows):
                    html_rows = []
                    for ri, row in enumerate(rows):
                        tag = "th" if ri == 0 else "td"
                        cells = "".join(DranimaContentManager._cell_to_html(tag, cell) for cell in row)
                        html_rows.append("  <tr>{}</tr>".format(cells))
                    output.append("<table>\n" + "\n".join(html_rows) + "\n</table>")
                i += 1
            elif block["kind"] == "heading":
                if block["text"].strip():
                    output.append("<h3>{}</h3>".format(escape(block["text"].strip(), quote=False)))
                i += 1
            elif block["kind"] in ("evolution", "gallery"):
                imgs = [(escape(img["src"], quote=True), escape(img.get("alt") or img.get("name", ""), quote=True),
                         escape(img.get("name", ""), quote=False)) for img in block["images"] if img["src"]]
                if block["kind"] == "evolution":
                    items = ['  <img src="{}" alt="{}" />'.format(*img) for img in imgs]
                else:
                    items = ['  <figure>\n    <img src="{0}" alt="{1}" />\n    <figcaption>{2}</figcaption>\n  </figure>'.format(*img)
                             if img[2] else '  <figure>\n    <img src="{0}" alt="{1}" />\n  </figure>'.format(*img) for img in imgs]
                if items:
                    output.append('<div class="{}-images">\n{}\n</div>'.format(block["kind"], "\n".join(items)))
                i += 1
            elif block["kind"] == "dradeck":
                output.append('<div class="dradeck">{}</div>'.format(escape(block.get("query", "").strip(), quote=False)))
                i += 1
            elif block["kind"] == "raw":
                output.append(block["html"])
                i += 1
            else:
                i += 1
        return "\n".join(output)

    def check(self, parent, label, value, setter):
        var = tk.BooleanVar(value=bool(value))
        ttk.Checkbutton(parent, text=label, variable=var,
                        command=lambda: (setter(var.get()), self.mark_unsaved())).pack(anchor=tk.W, pady=(0, 12))

    def _browse(self, var):
        p = filedialog.askopenfilename(initialdir=os.path.join(BASE_DIR, "images"),
                                       filetypes=[("Images", "*.png *.jpg *.jpeg *.gif *.webp *.avif *.svg"),
                                                  ("All files", "*.*")])
        if not p:
            return
        try:
            rel = os.path.relpath(p, BASE_DIR)
        except ValueError:
            rel = p
        var.set(rel.replace("\\", "/"))

    def _update_image_preview(self, preview, path, size=(260, 150)):
        path = path.strip()
        if not path:
            preview.configure(image="", text="")
            preview.image = None
            return
        if Image is None:
            preview.configure(image="", text="Install Pillow (py -m pip install pillow) to see image previews")
            preview.image = None
            return
        absolute_path = path if os.path.isabs(path) else os.path.join(BASE_DIR, path)
        try:
            with Image.open(absolute_path) as source:
                image = source.convert("RGBA")
                image.thumbnail(size)
                photo = ImageTk.PhotoImage(image)
        except (OSError, ValueError):
            preview.configure(image="", text="Preview unavailable")
            preview.image = None
            return
        preview.configure(image=photo, text="")
        preview.image = photo

    def edit_person(self, pid, membership, iid):
        data = self.data_store["credits.json"]
        person = next((t for t in data["team"] if t.get("id") == pid), None)
        if person is None:
            person = {"id": pid, "name": pid}
            data["team"].append(person)
        tree = self.trees["credits.json"]

        self._header("Team member")
        _, details, page, artworks_tab, sections_tab = self._editor_notebook("Details", "Artist page", "Artworks", "Sections")
        self.field(details, "Name", person.get("name"),
                   lambda v: (person.update(name=v), tree.item(iid, text=v or "(unnamed)")))

        def rename(new_id):
            old_id = person.get("id")
            person["id"] = new_id
            for category in data["categories"]:
                for member in category.get("members", []):
                    if member.get("id") == old_id:
                        member["id"] = new_id
            self._rename_references(old_id, new_id)

        self.field(details, "ID (links to this person are written @%s)" % (pid or "id"), pid, rename)
        self.field(details, "Alias", person.get("alias"), lambda v: person.update(alias=v or None))
        self.field(details, "Image", person.get("image"), lambda v: person.update(image=v or None), browse=True)
        self.field(details, "Link", person.get("link"), lambda v: person.update(link=v or None))
        links_box = []

        def show_links(clear=True):
            box = links_box[0]
            box.configure(state=tk.NORMAL)
            if person.get("artist"):
                if clear:
                    box.delete("1.0", tk.END)
                box.configure(state=tk.DISABLED)

        self.check(details, "Has an artist page (linked from the credits)", person.get("artist"),
                   lambda v: (person.update(artist=v or None), links_box and show_links()))
        if membership is not None:
            self.text_field(details, "Roles in this category (one per line)", "\n".join(membership.get("roles", [])),
                            lambda v: membership.update(roles=self._lines(v)), height=6)

        links_box.append(self.text_field(page, "Other links (one per line)", "\n".join(person.get("links") or []),
                                         lambda v: person.update(links=self._lines(v) or None), height=3))
        show_links(clear=False)
        self.html_field(page, "Intro", person.get("intro"), lambda v: person.update(intro=v), height=5)
        self.records_editor(artworks_tab, person, "artworks", "artwork", {"title": "New artwork", "image": None},
                            lambda parent, art: self.field(parent, "Image", art.get("image"),
                                                           lambda v: art.update(image=v or None), browse=True))
        self.sections_editor(sections_tab, person)

    def _rename_references(self, old_id, new_id):
        """A renamed page keeps its links: @old and @{old} become the new id everywhere."""
        if not old_id or old_id == new_id:
            return
        pattern = re.compile(r"@(\{)?%s(?(1)\})(?![\w-])" % re.escape(old_id))
        new_link = lambda match: "@{%s}" % new_id if match.group(1) else "@" + new_id

        def update(holder):
            for key, value in holder.items():
                if isinstance(value, str):
                    holder[key] = pattern.sub(new_link, value)
                elif isinstance(value, list):
                    for item in value:
                        if isinstance(item, dict):
                            update(item)

        for record in (self.data_store["wiki.json"]["entries"] + self.data_store["credits.json"]["team"]
                       + self.data_store[TABLE_FILE]["rows"]):
            update(record)
        for row in self.data_store[TABLE_FILE]["rows"]:
            if row.get("id") == old_id:
                row["id"] = new_id
        for category in self.data_store["wiki.json"]["categories"]:
            if category.get("page") == old_id:
                category["page"] = new_id

    def edit_guest(self, gi, iid):
        guest = self.data_store["credits.json"]["guests"][gi]
        tree = self.trees["credits.json"]
        self._header("Guest artist")
        f = ttk.Frame(self.editor)
        f.pack(fill=tk.X)
        self.field(f, "Name", guest.get("name"),
                   lambda v: (guest.update(name=v), tree.item(iid, text=v or "(unnamed)")))
        self.field(f, "Link", guest.get("link"), lambda v: guest.update(link=v or None))

    def edit_credits_category(self, ci, iid):
        cat = self.data_store["credits.json"]["categories"][ci]
        tree = self.trees["credits.json"]
        self._header("Team category")
        f = ttk.Frame(self.editor)
        f.pack(fill=tk.X)
        self.field(f, "Title", cat.get("title"),
                   lambda v: (cat.update(title=v), tree.item(iid, text=v or "(untitled)")))
        ttk.Label(f, text="New (Ctrl+N) adds a member in this category · drag members between categories",
                  style="Muted.TLabel").pack(anchor=tk.W, pady=(8, 0))

    def edit_faq(self, i, iid):
        item = self.data_store["faq.json"][i]
        tree = self.trees["faq.json"]
        self._header("FAQ entry")
        f = ttk.Frame(self.editor)
        f.pack(fill=tk.BOTH, expand=True)
        self.text_field(f, "Question", item.get("question"),
                        lambda v: (item.update(question=v), tree.item(iid, text=v or "(untitled)")), height=3)
        self.text_field(f, "Answer", item.get("answer"),
                        lambda v: item.update(answer=v), height=10, expand=True)

    def edit_news(self, category, i, iid):
        item = self.data_store["news.json"][category][i]
        tree = self.trees["news.json"]
        self._header("Article")
        _, details, content = self._editor_notebook("Details", "Content")
        self.field(details, "Title", item.get("title"),
                   lambda v: (item.update(title=v), tree.item(iid, text=v or "(untitled)")))
        self.field(details, "Description", item.get("description"), lambda v: item.update(description=v))
        self.field(details, "Image", item.get("image"), lambda v: item.update(image=v or None), browse=True)
        self.field(details, "Date (YYYY-MM-DD)", item.get("date"), lambda v: item.update(date=v))
        self.html_field(content, "", item.get("content"),
                        lambda v: item.update(content=v or None), height=16, expand=True)

    def edit_wiki_category(self, cid, iid):
        cat = next((c for c in self.data_store["wiki.json"]["categories"] if c.get("id") == cid), None)
        if cat is None:
            return
        tree = self.trees["wiki.json"]
        self._header("Wiki category")
        f = ttk.Frame(self.editor)
        f.pack(fill=tk.X)
        self.field(f, "Name", cat.get("name"),
                   lambda v: (cat.update(name=v), tree.item(iid, text=v or "(untitled)")))
        self.check(f, "Hidden from the wiki index (its pages, their links and the search keep working)", cat.get("hidden"),
                   lambda v: cat.update(hidden=v or None))
        self.field(f, "Page that lists its entries (id of a wiki page, optional)", cat.get("page"),
                   lambda v: cat.update(page=v or None))
        source = {"artists": "the Team tab (members with an artist page)"}.get(cat.get("source"))
        ttk.Label(f, text=f"id: {cid} · " + (f"its list comes from {source}" if source else
                  "New (Ctrl+N) adds an entry here · drag entries between categories"),
                  style="Muted.TLabel").pack(anchor=tk.W, pady=(8, 0))

    def edit_wiki_entry(self, ei, iid):
        entry = self.data_store["wiki.json"]["entries"][ei]
        tree = self.trees["wiki.json"]
        self._header("Wiki entry")
        _, details, sections_tab = self._editor_notebook("Details", "Sections")
        self.field(details, "Name", entry.get("name"),
                   lambda v: (entry.update(name=v), tree.item(iid, text=v or "(untitled)")))
        def rename(new_id):
            old_id = entry.get("id")
            entry["id"] = new_id
            self._rename_references(old_id, new_id)

        self.field(details, "ID (links to this page are written @%s)" % (entry.get("id") or "id"), entry.get("id"), rename)
        row = ttk.Frame(details)
        row.pack(fill=tk.X)
        col1 = ttk.Frame(row)
        col1.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10), anchor=tk.N)
        self.field(col1, "Icon", entry.get("icon"), lambda v: entry.update(icon=v or None), browse=True)
        col2 = ttk.Frame(row)
        col2.pack(side=tk.LEFT, fill=tk.X, expand=True, anchor=tk.N)
        self.field(col2, "Image", entry.get("image"), lambda v: entry.update(image=v or None), browse=True)
        self.text_field(details, "Infobox, one fact per line (Height: 45 cm)", entry.get("infobox"),
                        lambda v: entry.update(infobox=v) if v.strip() else entry.pop("infobox", None), height=4)
        self.field(details, "Color of its table cells, for types and DNA (#ffd1b2)", entry.get("color"),
                   lambda v: entry.update(color=v or None) if v else entry.pop("color", None))
        self.html_field(details, "Intro", entry.get("intro"),
                        lambda v: entry.update(intro=v or None), height=5)

        self.sections_editor(sections_tab, entry)

    def edit_dradeck_row(self, i, iid):
        table = self.data_store[TABLE_FILE]
        row = table["rows"][i]
        tree = self.trees[TABLE_FILE]
        self._header("Dranima")
        self.field(self.editor, "ID of its wiki page", row.get("id"),
                   lambda v: (row.update(id=v), tree.item(iid, text=v or "(untitled)")))
        self.field(self.editor, "Number (001, 002...)", row.get("number"),
                   lambda v: row.update(number=v) if v else row.pop("number", None))
        for column in table["columns"]:
            key = column.get("key") or column.get("title")
            label = column.get("title") + (" (%s)" % column["hint"] if column.get("hint") else "")
            self.field(self.editor, label, row.get(key),
                       lambda v, key=key: row.update({key: v}) if v else row.pop(key, None))

    def edit_dradeck_column(self, i, iid):
        column = self.data_store[TABLE_FILE]["columns"][i]
        tree = self.trees[TABLE_FILE]
        self._header("Column")
        self.field(self.editor, "Title", column.get("title"),
                   lambda v: (column.update(title=v), tree.item(iid, text=v or "(untitled)")))
        self.field(self.editor, "Key (do not change it once rows use it)", column.get("key"),
                   lambda v: column.update(key=v) if v else column.pop("key", None))
        self._column_fields(self.editor, column)

    def _column_fields(self, parent, column):
        for key, label in (("format", "Format (gender / empty)"),
                           ("hint", "Hint shown in the form")):
            self.field(parent, label, column.get(key),
                       lambda v, key=key: column.update({key: v}) if v else column.pop(key, None))

    @staticmethod
    def _lines(text):
        return [line.strip() for line in text.splitlines() if line.strip()]

    def sections_editor(self, tab, entry):
        self.records_editor(tab, entry, "sections", "section", {"title": "New section", "content": ""},
                            lambda parent, sec: self.html_field(parent, "Content", sec.get("content"),
                                                                lambda v: sec.update(content=v), height=8, expand=True))

    def records_editor(self, tab, entry, key, noun, template, build_fields):
        """Titled records stored under entry[key]: a list on the left, the selected one on the right."""
        records = entry.get(key) if isinstance(entry.get(key), list) else []
        wrap = ttk.Frame(tab)
        wrap.pack(fill=tk.BOTH, expand=True)
        left = ttk.Frame(wrap)
        left.pack(side=tk.LEFT, anchor=tk.N)
        lb = make_dark_listbox(left, width=26, height=18, exportselection=False)
        lb.pack()
        lbtns = ttk.Frame(left)
        lbtns.pack(fill=tk.X, pady=(4, 0))
        right = ttk.Frame(wrap)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(10, 0))

        def load_record(idx):
            for w in right.winfo_children():
                w.destroy()
            if not (0 <= idx < len(records)):
                return
            record = records[idx]

            def set_title(v, i=idx, r=record):
                r["title"] = v
                lb.delete(i)
                lb.insert(i, v or "(untitled)")
                lb.selection_set(i)

            self.field(right, f"{noun.capitalize()} title", record.get("title"), set_title)
            build_fields(right, record)

        def on_lb(_e):
            sel = lb.curselection()
            if sel:
                load_record(sel[0])

        def add_record():
            entry[key] = records
            records.append(dict(template))
            lb.insert(tk.END, records[-1]["title"])
            lb.selection_clear(0, tk.END)
            lb.selection_set(tk.END)
            load_record(len(records) - 1)
            self.mark_unsaved()

        def remove_record():
            sel = lb.curselection()
            if not sel:
                return
            idx = sel[0]
            del records[idx]
            lb.delete(idx)
            for w in right.winfo_children():
                w.destroy()
            if records:
                nxt = min(idx, len(records) - 1)
                lb.selection_set(nxt)
                load_record(nxt)
            else:
                show_empty_state()
            self.mark_unsaved()

        def show_empty_state():
            for w in right.winfo_children():
                w.destroy()
            ttk.Label(right, text=f"No {noun}s yet", style="Muted.TLabel").pack(anchor=tk.W, pady=(8, 6))
            ttk.Button(right, text=f"Add {noun}", command=add_record).pack(anchor=tk.W)

        lb.bind("<<ListboxSelect>>", on_lb)
        ttk.Button(lbtns, text=f"Add {noun}", command=add_record).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(lbtns, text="Remove", command=remove_record).pack(side=tk.LEFT, padx=(6, 0))
        for record in records:
            lb.insert(tk.END, record.get("title") or "(untitled)")
        if records:
            lb.selection_set(0)
            load_record(0)
        else:
            show_empty_state()

    def create_category(self):
        """Add a real category (Team or Wiki). System pseudo-categories stay pinned below."""
        fname = self._current_fname()
        data = self.data_store[fname]
        if fname == "credits.json":
            data.setdefault("categories", []).append({"title": "New Category", "members": []})
            new_iid = f"cat_{len(data['categories']) - 1}"
        elif fname == "wiki.json":
            cid = self._unique_id("new-category", [c.get("id") for c in data["categories"]])
            data["categories"].append({"id": cid, "name": "New Category"})
            new_iid = f"wcat_{cid}"
        else:
            self.set_status("Categories exist only for Team and Wiki")
            return
        self.mark_unsaved()
        self.refresh_tree(fname)
        self._select(fname, new_iid)
        self.after(80, lambda: self._first_field.focus_set() if self._first_field else None)

    def create_item(self):
        fname = self._current_fname()
        tree = self.trees[fname]
        sel = tree.selection()
        sel_iid = sel[0] if sel else ""
        data = self.data_store[fname]
        new_iid = None

        if fname in LIST_FILES:
            new = {"question": "New question?", "answer": ""}
            pos = int(sel_iid[5:]) + 1 if sel_iid.startswith("item_") else len(data)
            data.insert(pos, new)
            new_iid = f"item_{pos}"

        elif fname == TABLE_FILE:
            if sel_iid.startswith("col_") or sel_iid == "dcols":
                data["columns"].append({"title": "New column", "key": self._unique_id("column", [c.get("key") for c in data["columns"]])})
                new_iid = f"col_{len(data['columns']) - 1}"
            else:
                data["rows"].append({"id": self._unique_id("new-dranima", [r.get("id") for r in data["rows"]])})
                new_iid = f"row_{len(data['rows']) - 1}"

        elif fname == "news.json":
            category = "update"
            if sel_iid.startswith("news_"):
                category = sel_iid.split("_", 2)[1]
            articles = data[category]
            new = {"content": None, "date": datetime.now().strftime("%Y-%m-%d"), "description": "",
                   "image": None, "title": "New Article"}
            pos = int(sel_iid.rsplit("_", 1)[1]) + 1 if sel_iid.count("_") == 2 else len(articles)
            articles.insert(pos, new)
            new_iid = f"news_{category}_{pos}"

        elif fname == "credits.json":
            if sel_iid == "guests" or sel_iid.startswith("guest_"):
                data["guests"].append({"name": "New Guest", "link": None})
                new_iid = f"guest_{len(data['guests']) - 1}"
            else:
                if not data["categories"]:
                    self.set_status("No team category to add into")
                    return
                ci = 0
                if sel_iid.startswith("cat_"):
                    ci = int(sel_iid[4:])
                elif sel_iid.startswith("mem_"):
                    ci = int(sel_iid[4:].split("_")[0])
                mid = self._unique_id("new-member", [t.get("id") for t in data["team"]])
                data["team"].append({"id": mid, "name": "New Member", "image": None, "link": None, "alias": None})
                data["categories"][ci]["members"].append({"id": mid, "roles": []})
                new_iid = f"mem_{ci}_{len(data['categories'][ci]['members']) - 1}"

        elif fname == "wiki.json":
            cat = None
            if sel_iid.startswith("wcat_"):
                cat = sel_iid[5:] or None
            elif sel_iid.startswith("ent_"):
                cat = data["entries"][int(sel_iid[4:])].get("category")
            eid = self._unique_id("new-entry", [e.get("id") for e in data["entries"]])
            data["entries"].append({"category": cat, "content": None, "icon": None, "id": eid,
                                    "image": None, "intro": None, "name": "New Entry", "sections": []})
            new_iid = f"ent_{len(data['entries']) - 1}"

        if new_iid:
            self.mark_unsaved()
            self.refresh_tree(fname)
            self._select(fname, new_iid)
            self.after(80, lambda: self._first_field.focus_set() if self._first_field else None)

    @staticmethod
    def _unique_id(base, existing):
        if base not in existing:
            return base
        n = 2
        while f"{base}-{n}" in existing:
            n += 1
        return f"{base}-{n}"

    def delete_item(self):
        if not self.current:
            self.set_status("Select an item first")
            return
        fname, iid = self.current
        tree = self.trees[fname]
        if not tree.exists(iid):
            return
        label = tree.item(iid, "text")
        data = self.data_store[fname]

        # Built-in categories aren't user data and can't be deleted.
        if iid in ("guests", "uncat", "offcredits", "dcols", "drows") or (iid.startswith("news_") and iid.count("_") == 1):
            self.set_status("This category is built in and cannot be deleted")
            return

        child_note = ""
        if fname == "credits.json" and iid.startswith("cat_"):
            n = len(data["categories"][int(iid[4:])].get("members", []))
            if n:
                child_note = f"\n\nThis also deletes its {n} member(s)."
        elif fname == "wiki.json" and iid.startswith("wcat_"):
            n = sum(1 for e in data["entries"] if e.get("category") == iid[5:])
            if n:
                child_note = (f"\n\nThis also deletes its {n} entr{'y' if n == 1 else 'ies'} and breaks the links to them."
                              "\nTo only take it off the wiki index, tick Hidden instead.")
        elif fname == "wiki.json" and iid.startswith("ent_"):
            if any(row.get("id") == data["entries"][int(iid[4:])].get("id") for row in self.data_store[TABLE_FILE]["rows"]):
                child_note = "\n\nThis also deletes its row in the Dradeck table."
        if not messagebox.askyesno("Delete", f'Delete "{label}"?{child_note}'):
            return

        def prune_team(members):
            """Drop the people whose only membership was in the removed category, unless they have an artist page."""
            for m in members:
                mid = m.get("id")
                artist = any(t.get("id") == mid and t.get("artist") for t in data["team"])
                if not artist and not any(mm.get("id") == mid for c in data["categories"] for mm in c.get("members", [])):
                    data["team"][:] = [t for t in data["team"] if t.get("id") != mid]

        if fname in LIST_FILES:
            del data[int(iid[5:])]
        elif fname == TABLE_FILE:
            del data["rows" if iid.startswith("row_") else "columns"][int(iid[4:])]
        elif fname == "news.json" and iid.count("_") == 2:
            _, category, index = iid.split("_", 2)
            del data[category][int(index)]
        elif fname == "credits.json":
            if iid.startswith("person_"):
                del data["team"][int(iid[7:])]
            elif iid.startswith("mem_"):
                ci, mi = map(int, iid[4:].split("_"))
                prune_team([data["categories"][ci]["members"].pop(mi)])
            elif iid.startswith("guest_"):
                del data["guests"][int(iid[6:])]
            elif iid.startswith("cat_"):
                cat = data["categories"].pop(int(iid[4:]))
                prune_team(cat.get("members", []))
        elif fname == "wiki.json":
            if iid.startswith("ent_"):
                gone = data["entries"].pop(int(iid[4:])).get("id")
                rows = self.data_store[TABLE_FILE]["rows"]
                rows[:] = [row for row in rows if row.get("id") != gone]
                self.refresh_tree(TABLE_FILE)
            elif iid.startswith("wcat_"):
                cid = iid[5:]
                data["entries"][:] = [e for e in data["entries"] if e.get("category") != cid]
                data["categories"][:] = [c for c in data["categories"] if c.get("id") != cid]

        self.current = None
        self.mark_unsaved()
        self.refresh_tree(fname)
        self.clear_editor(HINT)
        self.set_status("Deleted")

    DRAG_THRESHOLD = 6   # pixels the mouse must travel before a click becomes a drag
    SCROLL_MARGIN = 24   # pixels from the tree's top or bottom edge where dragging scrolls it

    def _dnd_press(self, event, fname):
        iid = self.trees[fname].identify_row(event.y)
        self._drag = iid if iid and self._is_draggable(iid) else None
        self._drag_start = (event.x, event.y)
        self._drag_hover = None

    def _dnd_motion(self, event, fname):
        if not self._drag:
            return
        if self._drag_label is None:
            moved = abs(event.x - self._drag_start[0]) + abs(event.y - self._drag_start[1])
            if moved < self.DRAG_THRESHOLD:
                return
            self._start_drag(fname)
        self._drag_label.geometry(f"+{event.x_root + 14}+{event.y_root + 8}")
        self._hover(fname, self.trees[fname].identify_row(event.y))

    def _dnd_release(self, event, fname):
        drag, target = self._drag, self.trees[fname].identify_row(event.y)
        was_dragging = self._drag_label is not None
        self._end_drag(fname)
        if not was_dragging or not self._can_drop(fname, drag, target):
            return
        new_iid = self._perform_move(fname, drag, target)
        if new_iid:
            self.mark_unsaved()
            self.refresh_tree(fname)
            self._select(fname, new_iid)
            self.set_status("Moved")

    def _start_drag(self, fname):
        tree = self.trees[fname]
        self._drag_label = tk.Toplevel(self)
        self._drag_label.wm_overrideredirect(True)
        self._drag_label.wm_attributes("-topmost", True, "-alpha", 0.9)
        tk.Label(self._drag_label, text=tree.item(self._drag, "text"), background=COLORS["accent"],
                 foreground=COLORS["accent_fg"], padx=8, pady=3).pack()
        tree.configure(cursor="fleur")
        self._update_drag_feedback(fname)
        self._autoscroll(fname)
        self.status_var.set("Drop it on a highlighted row · Esc cancels")

    def _end_drag(self, fname):
        if self._drag_label is not None:
            self._drag_label.destroy()
            self._drag_label = None
            self._clear_drag_feedback(fname)
            self.trees[fname].configure(cursor="")
            self.status_var.set("")
        self._drag = None
        self._drag_hover = None

    def _hover(self, fname, iid):
        if iid != self._drag_hover:
            self._drag_hover = iid
            self._show_drop_destination(fname)
            self._update_drag_feedback(fname)

    def _autoscroll(self, fname):
        """Scroll while the dragged item is held near an edge, even when the mouse stays still."""
        if self._drag_label is None:
            return
        tree = self.trees[fname]
        y = tree.winfo_pointery() - tree.winfo_rooty()
        if y < self.SCROLL_MARGIN:
            tree.yview_scroll(-1, "units")
        elif y > tree.winfo_height() - self.SCROLL_MARGIN:
            tree.yview_scroll(1, "units")
        self._hover(fname, tree.identify_row(y))
        self.after(80, self._autoscroll, fname)

    @staticmethod
    def _is_category(iid):
        return (iid.startswith("cat_") or iid in ("guests", "uncat") or
                iid.startswith("wcat_") or (iid.startswith("news_") and iid.count("_") == 1))

    @staticmethod
    def _is_draggable(iid):
        return (iid.startswith(("mem_", "guest_", "ent_", "item_")) or
                (iid.startswith("news_") and iid.count("_") == 2))

    def _can_drop(self, fname, drag, target):
        if not target or target == drag:
            return False
        if fname in LIST_FILES:
            return drag.startswith("item_") and target.startswith("item_")
        if fname == "news.json":
            return (drag.startswith("news_") and drag.count("_") == 2 and
                    target.startswith("news_") and target.count("_") in (1, 2))
        if fname == "credits.json":
            return ((drag.startswith("mem_") and target.startswith(("cat_", "mem_"))) or
                    (drag.startswith("guest_") and target.startswith("guest_")))
        if fname == "wiki.json":
            return drag.startswith("ent_") and (target.startswith(("wcat_", "ent_")) or target == "uncat")
        return False

    def _clear_drag_feedback(self, fname):
        tree = self.trees[fname]
        for iid in self._iter_iids(tree):
            tree.item(iid, tags=())

    def _show_drop_destination(self, fname):
        target = self._drag_hover
        if not self._can_drop(fname, self._drag, target):
            self.status_var.set("This location cannot accept the item")
            return
        tree = self.trees[fname]
        label = tree.item(target, "text")
        if self._is_category(target):
            self.status_var.set(f"Drop in: {label}")
        else:
            self.status_var.set(f"Drop after: {label}")

    def _update_drag_feedback(self, fname):
        tree = self.trees[fname]
        for iid in self._iter_iids(tree):
            if iid == self._drag:
                tags = ("dragging",)
            elif iid == self._drag_hover and self._can_drop(fname, self._drag, iid):
                tags = ("drop-hover",)
            elif self._can_drop(fname, self._drag, iid):
                tags = ("drop-target",)
            elif self._is_category(iid):
                # Treeview has no alpha channel; muted text provides the half-opacity cue.
                tags = ("drop-disabled",)
            else:
                tags = ()
            tree.item(iid, tags=tags)

    def _perform_move(self, fname, drag, target):
        """Move/reorder `drag` relative to `target`. Only compatible structures accept a drop."""
        data = self.data_store[fname]

        if fname in LIST_FILES:
            if not target.startswith("item_"):
                return None
            i, j = int(drag[5:]), int(target[5:])
            t_obj = data[j]
            obj = data.pop(i)
            data.insert(data.index(t_obj) + 1, obj)
            return f"item_{data.index(obj)}"

        if fname == "news.json":
            if not self._can_drop(fname, drag, target):
                return None
            _, source_category, source_index = drag.split("_", 2)
            target_parts = target.split("_", 2)
            target_category = target_parts[1]
            article = data[source_category].pop(int(source_index))
            if len(target_parts) == 2:
                data[target_category].append(article)
            else:
                target_obj = data[target_category][int(target_parts[2])]
                data[target_category].insert(data[target_category].index(target_obj) + 1, article)
            return f"news_{target_category}_{data[target_category].index(article)}"

        if fname == "credits.json":
            if drag.startswith("mem_"):
                if target.startswith("cat_"):
                    cj, t_obj = int(target[4:]), None
                elif target.startswith("mem_"):
                    cj, mj = map(int, target[4:].split("_"))
                    t_obj = data["categories"][cj]["members"][mj]
                else:
                    return None  # guests: incompatible structure
                ci, mi = map(int, drag[4:].split("_"))
                m = data["categories"][ci]["members"].pop(mi)
                dest = data["categories"][cj]["members"]
                pos = dest.index(t_obj) + 1 if t_obj is not None else len(dest)
                dest.insert(pos, m)
                return f"mem_{cj}_{dest.index(m)}"
            if drag.startswith("guest_") and target.startswith("guest_"):
                i, j = int(drag[6:]), int(target[6:])
                t_obj = data["guests"][j]
                g = data["guests"].pop(i)
                data["guests"].insert(data["guests"].index(t_obj) + 1, g)
                return f"guest_{data['guests'].index(g)}"
            return None

        if fname == "wiki.json" and drag.startswith("ent_"):
            entries = data["entries"]
            e = entries[int(drag[4:])]
            if target.startswith("wcat_"):
                e["category"] = target[5:] or None
            elif target == "uncat":
                e["category"] = None
            elif target.startswith("ent_"):
                t_obj = entries[int(target[4:])]
                entries.remove(e)
                e["category"] = t_obj.get("category")
                entries.insert(entries.index(t_obj) + 1, e)
            else:
                return None
            return f"ent_{entries.index(e)}"

        return None

    def on_close(self):
        if self.unsaved:
            r = messagebox.askyesnocancel("Unsaved changes", "Save before closing?")
            if r is None:
                return
            if r:
                self.save_all()
                if self.unsaved:   # save failed: keep the window and the edits
                    return
        self.destroy()


if __name__ == "__main__":
    try:
        DranimaContentManager().mainloop()
    except Exception:
        # Never close silently: leave a log and, if possible, a dialog explaining why.
        import traceback
        report = traceback.format_exc()
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "editor_error.log"), "w", encoding="utf-8") as log:
                log.write(report)
        except Exception:
            pass
        try:
            messagebox.showerror("Dranima Content Manager failed to start", report)
        except Exception:
            pass
        raise
