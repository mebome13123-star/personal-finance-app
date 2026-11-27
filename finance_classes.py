"""Модель операций и хранение журнала в CSV."""

import csv
import os
import re
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import Enum
from pathlib import Path


class TransactionType(Enum):
    INCOME = "Доход"
    EXPENSE = "Расход"


@dataclass(frozen=True)
class Category:
    name: str
    type: TransactionType


CATEGORIES = (
    Category("Зарплата", TransactionType.INCOME),
    Category("Инвестиции", TransactionType.INCOME),
    Category("Продукты", TransactionType.EXPENSE),
    Category("Транспорт", TransactionType.EXPENSE),
    Category("Развлечения", TransactionType.EXPENSE),
)

FIELDS = ("Amount", "Category", "Type", "Date", "Description")
DEFAULT_FILE = Path(__file__).with_name("transactions.csv")
ZERO = Decimal("0.00")


def parse_amount(value):
    text = str(value).strip().replace(",", ".")
    if not re.fullmatch(r"[0-9]{1,18}(?:\.[0-9]{1,2}0*)?", text):
        raise ValueError("Введите сумму в рублях с точностью до копейки, например 350,50.")
    amount = Decimal(text)
    if amount <= 0:
        raise ValueError("Сумма должна быть больше нуля.")
    return amount.quantize(Decimal("0.01"))


@dataclass(frozen=True)
class Transaction:
    amount: Decimal
    category: Category
    date: date
    description: str = ""

    @classmethod
    def from_fields(cls, amount, category, date_text, description=""):
        date_text = date_text.strip()
        try:
            day = date.fromisoformat(date_text)
            if day.isoformat() != date_text:
                raise ValueError
        except ValueError:
            raise ValueError("Введите существующую дату в формате ГГГГ-ММ-ДД.")
        return cls(parse_amount(amount), category, day, description.strip())

    @property
    def signed_amount(self):
        if self.category.type is TransactionType.EXPENSE:
            return -self.amount
        return self.amount


class LedgerChangedError(Exception):
    """Другой экземпляр приложения уже обновил журнал."""


@contextmanager
def write_lock(filename):
    # Системная блокировка снимается при закрытии файла, в том числе после сбоя.
    with filename.with_suffix(".csv.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


class FinanceManager:
    def __init__(self, filename=DEFAULT_FILE):
        self.filename = Path(filename)
        self.categories = CATEGORIES
        self.transactions = self._read()

    def _read(self):
        try:
            source = self.filename.open(encoding="utf-8-sig", newline="")
        except FileNotFoundError:
            return []
        with source:
            reader = csv.DictReader(source, strict=True)
            categories = {category.name: category for category in self.categories}
            try:
                if tuple(reader.fieldnames or ()) != FIELDS:
                    raise ValueError("Заголовок CSV должен содержать " + ", ".join(FIELDS) + ".")
                rows = []
                for row in reader:
                    if None in row or None in row.values():
                        raise ValueError("Число полей отличается от заголовка.")
                    category = categories.get(row["Category"])
                    if category is None or row["Type"] != category.type.value:
                        raise ValueError("Проверьте категорию и тип операции.")
                    rows.append(Transaction.from_fields(
                        row["Amount"], category, row["Date"], row["Description"]
                    ))
                return rows
            except (csv.Error, ValueError) as error:
                raise ValueError(f"{self.filename.name}, строка {reader.line_num}: {error}") from error

    def _save(self, updated):
        with write_lock(self.filename):
            current = self._read()
            if current != self.transactions:
                self.transactions = current
                raise LedgerChangedError("Журнал изменился в другом окне. Проверьте обновлённую историю и повторите действие.")
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w", newline="", encoding="utf-8-sig",
                    dir=self.filename.parent, prefix=".finance-", suffix=".tmp", delete=False
                ) as target:
                    temporary = Path(target.name)
                    writer = csv.writer(target)
                    writer.writerow(FIELDS)
                    for item in updated:
                        writer.writerow((item.amount, item.category.name, item.category.type.value,
                                         item.date.isoformat(), item.description))
                os.replace(temporary, self.filename)
            finally:
                if temporary is not None and temporary.exists():
                    temporary.unlink()
        self.transactions = updated

    def add_transaction(self, transaction):
        self._save([*self.transactions, transaction])

    def delete_transaction(self, index):
        updated = self.transactions.copy()
        del updated[index]
        self._save(updated)

    def get_balance(self):
        return sum((item.signed_amount for item in self.transactions), ZERO)

    def get_category_summary(self):
        totals = {}
        for item in self.transactions:
            name = item.category.name
            totals[name] = totals.get(name, ZERO) + item.signed_amount
        return totals
