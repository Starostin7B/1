from abc import ABC, abstractmethod


class JunkItem:
    def __init__(self, name: str, quantity: int, value: float):
        self.name = str(name)
        self.quantity = int(quantity)
        self.value = float(value)

    def __eq__(self, other):
        if not isinstance(other, JunkItem):
            return NotImplemented
        return (
            self.name == other.name
            and self.quantity == other.quantity
            and self.value == other.value
        )

    def __repr__(self):
        return f"JunkItem(name={self.name!r}, quantity={self.quantity}, value={self.value})"


class StorageBackend(ABC):
    @abstractmethod
    def save(self, items: list[JunkItem]) -> None:
        pass

    @abstractmethod
    def load(self) -> list[JunkItem]:
        pass


class JunkStorage(StorageBackend):
    def __init__(self, filename: str = "junk_storage.csv", delimiter: str = "|"):
        self.filename = filename
        self.delimiter = delimiter

    def serialize(self, items: list[JunkItem], filename: str | None = None) -> None:
        target = filename or self.filename
        lines = []
        for item in items:
            formatted_value = str(item.value).replace(".", ",")
            lines.append(f"{item.name}{self.delimiter}{item.quantity}{self.delimiter}{formatted_value}")
        with open(target, "w", encoding="utf-8", newline="\n") as f:
            for line in lines:
                f.write(line + "\n")

    def parse(self, filename: str | None = None) -> list[JunkItem]:
        target = filename or self.filename
        result: list[JunkItem] = []
        try:
            with open(target, "r", encoding="utf-8") as f:
                for line_num, raw_line in enumerate(f, start=1):
                    line = raw_line.rstrip("\r\n")
                    if not line.strip():
                        continue
                    parts = line.split(self.delimiter)
                    if len(parts) != 3:
                        print(f"Warning: corrupted line {line_num} (expected 3 fields): {line!r}")
                        continue
                    raw_name, raw_qty, raw_val = [p.strip() for p in parts]
                    if not raw_name:
                        print(f"Warning: corrupted line {line_num} (empty name): {line!r}")
                        continue
                    try:
                        qty = int(raw_qty)
                    except ValueError:
                        print(f"Warning: corrupted line {line_num} (invalid quantity): {line!r}")
                        continue
                    normalized_val = raw_val.replace(",", ".")
                    try:
                        val = float(normalized_val)
                    except ValueError:
                        print(f"Warning: corrupted line {line_num} (invalid value): {line!r}")
                        continue
                    result.append(JunkItem(raw_name, qty, val))
        except FileNotFoundError:
            print(f"Warning: file {target!r} not found")
        return result

    def save(self, items: list[JunkItem]) -> None:
        self.serialize(items, self.filename)

    def load(self) -> list[JunkItem]:
        return self.parse(self.filename)


class Warehouse:
    def __init__(self, backend: StorageBackend):
        self._backend = backend
        self._items: list[JunkItem] = self._backend.load()

    def add_item(self, item: JunkItem) -> None:
        self._items.append(item)
        self._backend.save(self._items)

    def get_items(self) -> list[JunkItem]:
        return list(self._items)

    def find_by_name(self, query: str) -> list[JunkItem]:
        needle = query.lower()
        return [item for item in self._items if needle in item.name.lower()]


if __name__ == "__main__":
    filename = "junk_items.csv"
    initial_items = [
        JunkItem("Бляшанка", 5, 2.5),
        JunkItem("Стара плата", 3, 7.8),
        JunkItem("Купка дротів", 10, 1.2),
    ]

    storage = JunkStorage(filename)
    storage.serialize(initial_items, filename)
    loaded_items = storage.parse(filename)

    assert loaded_items == initial_items

    with open(filename, "a", encoding="utf-8") as f:
        f.write("Битий рядок\n")
        f.write("Гвинти|abc|1,5\n")
        f.write("Кабель|2|not_a_float\n")

    parsed_with_corrupted = storage.parse(filename)

    warehouse = Warehouse(storage)
    warehouse.add_item(JunkItem("Резистор", 20, 0.5))
    found = warehouse.find_by_name("плата")

    print("Loaded items:", loaded_items)
    print("Parsed after corrupted lines:", parsed_with_corrupted)
    print("Warehouse items:", warehouse.get_items())
    print("Search 'плата':", found)