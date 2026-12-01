from __future__ import annotations

import csv
import os
import tkinter as tk
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from tkinter import filedialog, messagebox, ttk
from typing import List, Optional, Tuple
from uuid import uuid4


CSV_HEADERS = ["id", "name", "category", "quantity", "price", "location", "created_at"]


class ValidationError(Exception):
    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field
        self.message = message


@dataclass
class Product:
    id: str
    name: str
    category: str
    quantity: int
    price: float
    location: str
    created_at: str


class InventoryRepository(ABC):
    @abstractmethod
    def load(self, source_path: Optional[str] = None) -> List[Product]:
        pass

    @abstractmethod
    def save(self, products: List[Product], target_path: Optional[str] = None) -> str:
        pass

    @property
    @abstractmethod
    def current_path(self) -> Optional[str]:
        pass


class CsvInventoryRepository(InventoryRepository):
    def __init__(self, default_path: str = "inventory.csv"):
        self._path: Optional[str] = default_path

    @property
    def current_path(self) -> Optional[str]:
        return self._path

    @staticmethod
    def _parse_float_comma_or_dot(raw: str) -> float:
        cleaned = raw.strip().replace(",", ".")
        if not cleaned or any(ch.isspace() for ch in cleaned):
            raise ValueError("Invalid float")
        return float(cleaned)

    def load(self, source_path: Optional[str] = None) -> List[Product]:
        path = source_path or self._path
        if not path:
            raise ValueError("File path is not set")

        if not os.path.exists(path):
            self._path = path
            return []

        loaded: List[Product] = []
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            if not reader.fieldnames:
                raise ValueError("CSV file is empty or missing headers")

            missing = [col for col in CSV_HEADERS if col not in reader.fieldnames]
            if missing:
                raise ValueError(f"Missing CSV columns: {', '.join(missing)}")

            for row_num, row in enumerate(reader, start=2):
                if not row or all((v or "").strip() == "" for v in row.values()):
                    continue

                raw_id = (row.get("id") or "").strip()
                raw_name = (row.get("name") or "").strip()
                raw_category = (row.get("category") or "").strip()
                raw_qty = (row.get("quantity") or "").strip()
                raw_price = (row.get("price") or "").strip()
                raw_location = (row.get("location") or "").strip()
                raw_created = (row.get("created_at") or "").strip()

                if not raw_id or not raw_name or not raw_category:
                    raise ValueError(f"Row {row_num}: missing required text fields")

                try:
                    qty = int(raw_qty)
                except ValueError as exc:
                    raise ValueError(f"Row {row_num}: invalid quantity '{raw_qty}'") from exc

                if qty < 0:
                    raise ValueError(f"Row {row_num}: quantity must be >= 0")

                try:
                    price = self._parse_float_comma_or_dot(raw_price)
                except ValueError as exc:
                    raise ValueError(f"Row {row_num}: invalid price '{raw_price}'") from exc

                if price < 0:
                    raise ValueError(f"Row {row_num}: price must be >= 0")

                created_at = raw_created or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                loaded.append(
                    Product(
                        id=raw_id,
                        name=raw_name,
                        category=raw_category,
                        quantity=qty,
                        price=price,
                        location=raw_location,
                        created_at=created_at,
                    )
                )

        self._path = path
        return loaded

    def save(self, products: List[Product], target_path: Optional[str] = None) -> str:
        path = target_path or self._path
        if not path:
            raise ValueError("Target file path is not specified")

        parent_dir = os.path.dirname(os.path.abspath(path))
        if parent_dir and not os.path.exists(parent_dir):
            os.makedirs(parent_dir, exist_ok=True)

        with open(path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
            writer.writeheader()
            for item in products:
                writer.writerow(
                    {
                        "id": item.id,
                        "name": item.name,
                        "category": item.category,
                        "quantity": item.quantity,
                        "price": f"{item.price:.2f}",
                        "location": item.location,
                        "created_at": item.created_at,
                    }
                )

        self._path = path
        return path


class InventoryApp(tk.Tk):
    VISIBLE_COLUMNS = ("id", "name", "category", "quantity", "price", "location")

    def __init__(self, repository: InventoryRepository):
        super().__init__()
        self.repository = repository
        self.title("Облік товарів на складі")
        self.geometry("1120x640")
        self.minsize(920, 520)

        self._products: List[Product] = []
        self._sort_column: Optional[str] = None
        self._sort_descending: bool = False
        self._default_entry_bg: str = ""

        self._build_menu()
        self._build_layout()
        self._load_initial_data()

    def _build_menu(self) -> None:
        menubar = tk.Menu(self)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Відкрити...", command=self._on_open_csv)
        file_menu.add_command(label="Зберегти", command=self._on_save_csv)
        file_menu.add_command(label="Зберегти як...", command=self._on_save_as_csv)
        file_menu.add_separator()
        file_menu.add_command(label="Вихід", command=self.destroy)
        menubar.add_cascade(label="Файл", menu=file_menu)
        self.config(menu=menubar)

    def _build_layout(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        # Top search bar
        top_frame = ttk.Frame(self, padding=(10, 8, 10, 4))
        top_frame.grid(row=0, column=0, sticky="ew")
        top_frame.columnconfigure(1, weight=1)

        ttk.Label(top_frame, text="Пошук (назва / категорія):").grid(
            row=0, column=0, padx=(0, 8), sticky="w"
        )
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._refresh_table())
        search_entry = ttk.Entry(top_frame, textvariable=self.search_var)
        search_entry.grid(row=0, column=1, sticky="ew")

        clear_search_btn = ttk.Button(
            top_frame, text="Скинути пошук", command=lambda: self.search_var.set("")
        )
        clear_search_btn.grid(row=0, column=2, padx=(8, 0))

        # Main split area: left table, right form
        main_pane = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        main_pane.grid(row=1, column=0, sticky="nsew", padx=10, pady=4)

        table_frame = ttk.Frame(main_pane, padding=(0, 0, 6, 0))
        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)

        headings = {
            "id": "ID",
            "name": "Назва",
            "category": "Категорія",
            "quantity": "Кількість",
            "price": "Ціна",
            "location": "Склад / полиця",
        }
        widths = {
            "id": 110,
            "name": 210,
            "category": 140,
            "quantity": 95,
            "price": 100,
            "location": 150,
        }

        self.tree = ttk.Treeview(
            table_frame,
            columns=self.VISIBLE_COLUMNS,
            show="headings",
            selectmode="browse",
        )
        for col in self.VISIBLE_COLUMNS:
            self.tree.heading(
                col,
                text=headings[col],
                command=lambda c=col: self._on_sort_column(c),
            )
            anchor = tk.E if col in ("quantity", "price") else tk.W
            self.tree.column(col, width=widths[col], anchor=anchor, stretch=True)

        y_scroll = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        x_scroll = ttk.Scrollbar(table_frame, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")
        self.tree.bind("<<TreeviewSelect>>", self._on_row_selected)

        main_pane.add(table_frame, weight=3)

        # Right form frame
        form_frame = ttk.LabelFrame(main_pane, text="Картка товару", padding=12)
        form_frame.columnconfigure(1, weight=1)

        self.fields: dict[str, tk.Entry] = {}
        field_defs: List[Tuple[str, str]] = [
            ("id", "ID (унікальний):"),
            ("name", "Назва*:"),
            ("category", "Категорія*:"),
            ("quantity", "Кількість (ціле ≥ 0)*:"),
            ("price", "Ціна (≥ 0)*:"),
            ("location", "Склад / полиця:"),
        ]

        for idx, (key, label_text) in enumerate(field_defs):
            ttk.Label(form_frame, text=label_text).grid(
                row=idx, column=0, sticky="w", pady=(0, 8), padx=(0, 8)
            )
            entry = tk.Entry(form_frame)
            entry.grid(row=idx, column=1, sticky="ew", pady=(0, 8))
            entry.bind("<FocusIn>", lambda _e, k=key: self._clear_field_highlight(k))
            self.fields[key] = entry

        self._default_entry_bg = self.fields["name"].cget("bg")

        btn_frame = ttk.Frame(form_frame)
        btn_frame.grid(row=len(field_defs), column=0, columnspan=2, pady=(8, 0), sticky="ew")
        btn_frame.columnconfigure((0, 1), weight=1)

        ttk.Button(btn_frame, text="Додати", command=self._on_add).grid(
            row=0, column=0, padx=(0, 4), pady=(0, 6), sticky="ew"
        )
        ttk.Button(btn_frame, text="Оновити", command=self._on_update).grid(
            row=0, column=1, padx=(4, 0), pady=(0, 6), sticky="ew"
        )
        ttk.Button(btn_frame, text="Видалити", command=self._on_delete).grid(
            row=1, column=0, padx=(0, 4), sticky="ew"
        )
        ttk.Button(btn_frame, text="Очистити форму", command=self._on_clear_form).grid(
            row=1, column=1, padx=(4, 0), sticky="ew"
        )

        main_pane.add(form_frame, weight=1)

        # Status bar
        self.status_var = tk.StringVar(value="Готово")
        status_bar = ttk.Label(
            self,
            textvariable=self.status_var,
            relief=tk.SUNKEN,
            anchor=tk.W,
            padding=(8, 4),
        )
        status_bar.grid(row=2, column=0, sticky="ew")

    def _set_status(self, message: str) -> None:
        self.status_var.set(message)

    def _clear_all_highlights(self) -> None:
        for entry in self.fields.values():
            entry.configure(bg=self._default_entry_bg)

    def _clear_field_highlight(self, field_name: str) -> None:
        if field_name in self.fields:
            self.fields[field_name].configure(bg=self._default_entry_bg)

    def _highlight_error_field(self, field_name: str) -> None:
        self._clear_all_highlights()
        if field_name in self.fields:
            self.fields[field_name].configure(bg="#ffd6d6")
            self.fields[field_name].focus_set()

    def _generate_unique_id(self) -> str:
        existing_ids = {p.id for p in self._products}
        while True:
            candidate = f"ITM-{uuid4().hex[:6].upper()}"
            if candidate not in existing_ids:
                return candidate

    def _read_and_validate_form(self, editing_product: Optional[Product] = None) -> Product:
        self._clear_all_highlights()

        raw_id = self.fields["id"].get().strip()
        name = self.fields["name"].get().strip()
        category = self.fields["category"].get().strip()
        raw_qty = self.fields["quantity"].get().strip()
        raw_price = self.fields["price"].get().strip()
        location = self.fields["location"].get().strip()

        if not name:
            raise ValidationError("name", "Помилка: вкажіть назву товару.")

        if not category:
            raise ValidationError("category", "Помилка: вкажіть категорію товару.")

        if not raw_qty:
            raise ValidationError("quantity", "Помилка: вкажіть кількість (ціле число ≥ 0).")
        try:
            quantity = int(raw_qty)
        except ValueError as exc:
            raise ValidationError("quantity", "Помилка: кількість має бути цілим числом.") from exc
        if quantity < 0:
            raise ValidationError("quantity", "Помилка: кількість не може бути меншою за 0.")

        if not raw_price:
            raise ValidationError("price", "Помилка: вкажіть ціну (число ≥ 0).")
        try:
            price = CsvInventoryRepository._parse_float_comma_or_dot(raw_price)
        except ValueError as exc:
            raise ValidationError("price", "Помилка: некоректний формат ціни.") from exc
        if price < 0:
            raise ValidationError("price", "Помилка: ціна не може бути меншою за 0.")

        product_id = raw_id if raw_id else self._generate_unique_id()
        existing_ids = {
            p.id for p in self._products if editing_product is None or p is not editing_product
        }
        if product_id in existing_ids:
            raise ValidationError("id", f"Помилка: ID '{product_id}' уже використовується.")

        created_at = (
            editing_product.created_at
            if editing_product is not None
            else datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        )

        return Product(
            id=product_id,
            name=name,
            category=category,
            quantity=quantity,
            price=price,
            location=location,
            created_at=created_at,
        )

    def _get_filtered_sorted_products(self) -> List[Product]:
        query = self.search_var.get().strip().lower()
        if query:
            items = [
                p
                for p in self._products
                if query in p.name.lower() or query in p.category.lower()
            ]
        else:
            items = list(self._products)

        if self._sort_column:
            col = self._sort_column

            def sort_key(p: Product):
                if col == "quantity":
                    return p.quantity
                if col == "price":
                    return p.price
                return getattr(p, col).lower()

            items.sort(key=sort_key, reverse=self._sort_descending)

        return items

    def _refresh_table(self, select_id: Optional[str] = None) -> None:
        selected_before = select_id
        if selected_before is None:
            sel = self.tree.selection()
            if sel:
                selected_before = sel[0]

        for row_id in self.tree.get_children():
            self.tree.delete(row_id)

        visible_items = self._get_filtered_sorted_products()
        for item in visible_items:
            values = (
                item.id,
                item.name,
                item.category,
                item.quantity,
                f"{item.price:.2f}",
                item.location,
            )
            self.tree.insert("", tk.END, iid=item.id, values=values)

        if selected_before and self.tree.exists(selected_before):
            self.tree.selection_set(selected_before)
            self.tree.see(selected_before)

    def _on_sort_column(self, column: str) -> None:
        if self._sort_column == column:
            self._sort_descending = not self._sort_descending
        else:
            self._sort_column = column
            self._sort_descending = False

        self._refresh_table()
        direction = "за спаданням" if self._sort_descending else "за зростанням"
        self._set_status(f"Сортування за '{column}' ({direction})")

    def _on_row_selected(self, _event=None) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        prod_id = sel[0]
        product = next((p for p in self._products if p.id == prod_id), None)
        if not product:
            return

        self._clear_all_highlights()
        self.fields["id"].delete(0, tk.END)
        self.fields["id"].insert(0, product.id)

        self.fields["name"].delete(0, tk.END)
        self.fields["name"].insert(0, product.name)

        self.fields["category"].delete(0, tk.END)
        self.fields["category"].insert(0, product.category)

        self.fields["quantity"].delete(0, tk.END)
        self.fields["quantity"].insert(0, str(product.quantity))

        self.fields["price"].delete(0, tk.END)
        self.fields["price"].insert(0, f"{product.price:.2f}")

        self.fields["location"].delete(0, tk.END)
        self.fields["location"].insert(0, product.location)

    def _on_clear_form(self) -> None:
        self._clear_all_highlights()
        for entry in self.fields.values():
            entry.delete(0, tk.END)
        self.tree.selection_remove(self.tree.selection())
        self._set_status("Форму очищено")

    def _on_add(self) -> None:
        try:
            new_product = self._read_and_validate_form(editing_product=None)
        except ValidationError as err:
            self._highlight_error_field(err.field)
            self._set_status(err.message)
            return

        self._products.append(new_product)
        self._refresh_table(select_id=new_product.id)
        self._set_status(f"Додано товар '{new_product.name}' (ID: {new_product.id})")

    def _on_update(self) -> None:
        sel = self.tree.selection()
        if not sel:
            self._set_status("Помилка: оберіть запис у таблиці для оновлення.")
            return

        target_id = sel[0]
        idx = next((i for i, p in enumerate(self._products) if p.id == target_id), None)
        if idx is None:
            self._set_status("Помилка: вибраний запис не знайдено в пам'яті.")
            return

        current_product = self._products[idx]
        try:
            updated_product = self._read_and_validate_form(editing_product=current_product)
        except ValidationError as err:
            self._highlight_error_field(err.field)
            self._set_status(err.message)
            return

        self._products[idx] = updated_product
        self._refresh_table(select_id=updated_product.id)
        self._set_status(f"Оновлено товар '{updated_product.name}' (ID: {updated_product.id})")

    def _on_delete(self) -> None:
        sel = self.tree.selection()
        if not sel:
            self._set_status("Помилка: оберіть запис у таблиці для видалення.")
            return

        target_id = sel[0]
        product = next((p for p in self._products if p.id == target_id), None)
        if not product:
            return

        confirmed = messagebox.askyesno(
            "Підтвердження видалення",
            f"Видалити товар '{product.name}' (ID: {product.id})?",
        )
        if not confirmed:
            self._set_status("Видалення скасовано")
            return

        self._products = [p for p in self._products if p.id != target_id]
        self._refresh_table()
        self._on_clear_form()
        self._set_status(f"Видалено товар '{product.name}' (ID: {product.id})")

    def _load_initial_data(self) -> None:
        path = self.repository.current_path
        if path and os.path.exists(path):
            try:
                self._products = self.repository.load(path)
                self._refresh_table()
                self._set_status(f"Завантажено {len(self._products)} записів із {path}")
            except Exception as exc:
                self._set_status(f"Помилка читання '{path}': {exc}")
                messagebox.showerror("Помилка CSV", f"Не вдалося завантажити файл:\n{exc}")
        else:
            self._products = []
            self._refresh_table()
            self._set_status("Новий список товарів (CSV ще не створено)")

    def _on_open_csv(self) -> None:
        file_path = filedialog.askopenfilename(
            title="Відкрити CSV-файл",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not file_path:
            return

        try:
            loaded = self.repository.load(file_path)
        except Exception as exc:
            self._set_status(f"Помилка відкриття файлу: {exc}")
            messagebox.showerror("Помилка відкриття CSV", f"Не вдалося завантажити дані:\n{exc}")
            return

        self._products = loaded
        self._on_clear_form()
        self._refresh_table()
        self._set_status(f"Завантажено {len(self._products)} записів із {file_path}")

    def _on_save_csv(self) -> None:
        if not self.repository.current_path:
            self._on_save_as_csv()
            return

        try:
            saved_path = self.repository.save(self._products)
        except Exception as exc:
            self._set_status(f"Помилка збереження: {exc}")
            messagebox.showerror("Помилка збереження", f"Не вдалося зберегти файл:\n{exc}")
            return

        self._set_status(f"Збережено {len(self._products)} записів у {saved_path}")

    def _on_save_as_csv(self) -> None:
        file_path = filedialog.asksaveasfilename(
            title="Зберегти CSV-файл як",
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not file_path:
            return

        try:
            saved_path = self.repository.save(self._products, target_path=file_path)
        except Exception as exc:
            self._set_status(f"Помилка збереження: {exc}")
            messagebox.showerror("Помилка збереження", f"Не вдалося зберегти файл:\n{exc}")
            return

        self._set_status(f"Збережено {len(self._products)} записів у {saved_path}")


if __name__ == "__main__":
    repo = CsvInventoryRepository(default_path="inventory.csv")
    app = InventoryApp(repository=repo)
    app.mainloop()