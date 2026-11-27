"""Оконное приложение для учёта личных финансов."""

import tkinter as tk
from datetime import date
from tkinter import messagebox, ttk

from finance_classes import FinanceManager, LedgerChangedError, Transaction, TransactionType, ZERO


INK = "#1e2e31"
MUTED = "#536669"
GREEN = "#14634f"
RED = "#9f3e32"
PAPER = "#ffffff"
CANVAS = "#f2f5f4"
FONT = "Segoe UI"


def money(value, signed=False):
    prefix = "+" if signed and value > 0 else ""
    return prefix + format(value, ",.2f").replace(",", " ").replace(".", ",") + " ₽"


def configure_styles(root):
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=(FONT, 10), foreground=INK)
    style.configure("TFrame", background=CANVAS)
    style.configure("Card.TFrame", background=PAPER)
    style.configure("TLabel", background=CANVAS)
    style.configure("Title.TLabel", font=(FONT, 22, "bold"))
    style.configure("Section.TLabel", background=PAPER, font=(FONT, 13, "bold"))
    style.configure("Caption.TLabel", background=PAPER, foreground=MUTED)
    style.configure("Value.TLabel", background=PAPER, font=(FONT, 17, "bold"))
    style.configure("TButton", padding=(12, 6))
    style.configure("Accent.TButton", background=GREEN, foreground=PAPER)
    style.map("Accent.TButton", background=[("pressed", "#0c4436"), ("active", "#195943")],
              foreground=[("active", PAPER)])
    style.configure("Treeview", background=PAPER, fieldbackground=PAPER, rowheight=30,
                    borderwidth=0)
    style.configure("Treeview.Heading", background="#e9efed", foreground=MUTED,
                    font=(FONT, 10, "bold"), padding=(5, 5))
    style.map("Treeview", background=[("selected", "#d5e8e3")],
              foreground=[("selected", INK)])


def make_table(parent, columns):
    table = ttk.Treeview(parent, columns=[key for key, *_ in columns],
                         show="headings", selectmode="browse", height=5)
    scroll = ttk.Scrollbar(parent, orient="vertical", command=table.yview)
    table.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    table.pack(side="left", fill="both", expand=True)
    for key, title, width, anchor, stretch in columns:
        table.heading(key, text=title, anchor=anchor)
        table.column(key, width=width, minwidth=55, anchor=anchor, stretch=stretch)
    table.tag_configure("income", foreground=GREEN)
    table.tag_configure("expense", foreground=RED)
    return table


class FinanceApp:
    def __init__(self, root, manager):
        self.root = root
        self.manager = manager
        self.analytics_window = None
        root.title("Учёт личных финансов")
        root.geometry("980x650")
        root.minsize(780, 545)
        root.configure(background=CANVAS)
        configure_styles(root)
        self.body = ttk.Frame(root, padding=(20, 14))
        self.body.pack(fill="both", expand=True)
        ttk.Label(self.body, text="Личные финансы", style="Title.TLabel").pack(anchor="w", pady=(0, 10))
        self.build_totals()
        self.build_form()
        self.build_history()
        self.refresh()
        self.amount_entry.focus_set()

    def build_totals(self):
        band = ttk.Frame(self.body, style="Card.TFrame", padding=(16, 10))
        band.pack(fill="x", pady=(0, 9))
        self.total_labels = []
        for col, title in enumerate(("Текущий баланс", "Доходы", "Расходы")):
            band.columnconfigure(col, weight=1, uniform="totals")
            ttk.Label(band, text=title, style="Caption.TLabel").grid(row=0, column=col, sticky="w")
            label = ttk.Label(band, style="Value.TLabel")
            label.grid(row=1, column=col, sticky="w")
            self.total_labels.append(label)

    def build_form(self):
        form = ttk.Frame(self.body, style="Card.TFrame", padding=(16, 12))
        form.pack(fill="x", pady=(0, 9))
        ttk.Label(form, text="Новая операция", style="Section.TLabel").grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, 7))
        self.amount = tk.StringVar()
        self.category = tk.StringVar(value=self.manager.categories[0].name)
        self.day = tk.StringVar(value=date.today().isoformat())
        self.notes = tk.StringVar()
        self.amount_entry = ttk.Entry(form, textvariable=self.amount, width=12)
        category_box = ttk.Combobox(form, textvariable=self.category, width=14, state="readonly",
                                    values=[c.name for c in self.manager.categories])
        day_entry = ttk.Entry(form, textvariable=self.day, width=12)
        notes_entry = ttk.Entry(form, textvariable=self.notes)
        fields = (
            ("Сумма, ₽", self.amount_entry, 1),
            ("Категория", category_box, 1),
            ("Дата (ГГГГ-ММ-ДД)", day_entry, 1),
            ("Описание (необязательно)", notes_entry, 3),
        )
        for col, (caption, widget, weight) in enumerate(fields):
            form.columnconfigure(col, weight=weight)
            ttk.Label(form, text=caption, style="Caption.TLabel").grid(row=1, column=col, sticky="w")
            widget.grid(row=2, column=col, sticky="ew", padx=(0, 9), pady=(3, 0))
        for entry in (self.amount_entry, day_entry, notes_entry):
            entry.bind("<Return>", lambda _event: self.add_transaction())
        self.add_button = ttk.Button(form, text="Добавить", style="Accent.TButton",
                                     command=self.add_transaction)
        self.add_button.grid(row=2, column=4)

    def build_history(self):
        card = ttk.Frame(self.body, style="Card.TFrame", padding=(16, 12))
        card.pack(fill="both", expand=True)
        bar = ttk.Frame(card, style="Card.TFrame")
        bar.pack(fill="x", pady=(0, 9))
        ttk.Label(bar, text="История операций", style="Section.TLabel").pack(side="left")
        self.analytics_button = ttk.Button(bar, text="Аналитика", command=self.show_analytics)
        self.analytics_button.pack(side="right")
        self.delete_button = ttk.Button(bar, text="Удалить выбранную", command=self.delete_transaction)
        self.delete_button.pack(side="right", padx=(0, 8))
        area = ttk.Frame(card, style="Card.TFrame")
        area.pack(fill="both", expand=True)
        self.tree = make_table(area, (
            ("date", "Дата", 102, "w", False),
            ("category", "Категория", 125, "w", True),
            ("type", "Тип", 86, "w", False),
            ("amount", "Сумма", 132, "e", True),
            ("notes", "Описание", 225, "w", True),
        ))
        self.empty_label = ttk.Label(self.tree, text="Добавьте первую операцию в форме выше.",
                                     style="Caption.TLabel")
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self.update_delete_button())
        self.tree.bind("<Delete>", lambda _event: self.delete_transaction())

    def update_delete_button(self):
        self.delete_button.state(["!disabled"] if self.tree.selection() else ["disabled"])

    def refresh(self):
        summary = self.manager.get_category_summary()
        income = sum((v for v in summary.values() if v > 0), ZERO)
        expense = sum((-v for v in summary.values() if v < 0), ZERO)
        balance = self.manager.get_balance()
        for label, value, color in zip(self.total_labels, (balance, income, expense),
                                       (RED if balance < 0 else INK, GREEN, RED)):
            label.configure(text=money(value), foreground=color)
        self.tree.delete(*self.tree.get_children())
        rows = sorted(enumerate(self.manager.transactions), key=lambda row: (row[1].date, row[0]),
                      reverse=True)
        for index, item in rows:
            tag = "income" if item.category.type is TransactionType.INCOME else "expense"
            self.tree.insert("", "end", iid=str(index), tags=(tag,), values=(
                item.date.isoformat(), item.category.name, item.category.type.value,
                money(item.signed_amount, signed=True), item.description
            ))
        if rows:
            self.empty_label.place_forget()
        else:
            self.empty_label.place(relx=0.5, rely=0.55, anchor="center")
        self.update_delete_button()
        if self.analytics_window is not None:
            self.fill_analytics()

    def save_change(self, action, *args):
        try:
            action(*args)
        except LedgerChangedError as error:
            self.refresh()
            messagebox.showwarning("История обновлена", str(error), parent=self.root)
            return False
        except (OSError, ValueError) as error:
            messagebox.showerror("Ошибка сохранения", str(error), parent=self.root)
            return False
        self.refresh()
        return True

    def add_transaction(self):
        category = next((c for c in self.manager.categories if c.name == self.category.get()), None)
        if category is None:
            messagebox.showwarning("Проверьте категорию", "Выберите категорию из списка.", parent=self.root)
            return
        try:
            item = Transaction.from_fields(self.amount.get(), category, self.day.get(), self.notes.get())
        except ValueError as error:
            messagebox.showwarning("Проверьте операцию", str(error), parent=self.root)
            return
        if self.save_change(self.manager.add_transaction, item):
            self.amount.set("")
            self.notes.set("")
            self.amount_entry.focus_set()

    def delete_transaction(self):
        selected = self.tree.selection()
        if not selected:
            return
        index = int(selected[0])
        item = self.manager.transactions[index]
        confirmed = messagebox.askyesno(
            "Удалить операцию?",
            f"{item.date:%d.%m.%Y} · {item.category.name} · {money(item.signed_amount, True)}\n\nУдалить эту запись из истории?",
            parent=self.root, default="no")
        if confirmed:
            self.save_change(self.manager.delete_transaction, index)

    def show_analytics(self):
        if self.analytics_window is not None:
            self.analytics_window.deiconify()
            self.analytics_window.lift()
            return
        window = self.analytics_window = tk.Toplevel(self.root)
        window.title("Аналитика по категориям")
        window.geometry("520x370")
        window.minsize(390, 300)
        window.transient(self.root)
        window.protocol("WM_DELETE_WINDOW", self.close_analytics)
        pane = ttk.Frame(window, style="Card.TFrame", padding=16)
        pane.pack(fill="both", expand=True)
        ttk.Label(pane, text="Суммы по категориям", style="Section.TLabel").pack(anchor="w", pady=(0, 10))
        area = ttk.Frame(pane, style="Card.TFrame")
        area.pack(fill="both", expand=True)
        self.summary_tree = make_table(area, (
            ("category", "Категория", 132, "w", True),
            ("type", "Тип", 82, "w", False),
            ("total", "Итого", 142, "e", True),
        ))
        self.fill_analytics()

    def fill_analytics(self):
        self.summary_tree.delete(*self.summary_tree.get_children())
        totals = self.manager.get_category_summary()
        for category in self.manager.categories:
            value = totals.get(category.name, ZERO)
            tags = ("income",) if value > 0 else ("expense",) if value < 0 else ()
            self.summary_tree.insert("", "end", tags=tags,
                                     values=(category.name, category.type.value, money(value, signed=True)))

    def close_analytics(self):
        self.analytics_window.destroy()
        self.analytics_window = None


def main():
    root = tk.Tk()
    root.withdraw()
    try:
        manager = FinanceManager()
    except (OSError, ValueError) as error:
        messagebox.showerror("Не удалось открыть журнал", str(error), parent=root)
        root.destroy()
        return
    FinanceApp(root, manager)
    root.deiconify()
    root.mainloop()


if __name__ == "__main__":
    main()
