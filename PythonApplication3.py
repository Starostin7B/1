from functools import wraps
import re


def _parse_amount(item):
    if not isinstance(item, str):
        return None
    parts = item.strip().split()
    if len(parts) != 2:
        return None
    _, raw_amount = parts
    if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)", raw_amount):
        return None
    try:
        return float(raw_amount)
    except ValueError:
        return None


def shadow(limit=200):
    def decorator(gen_func):
        @wraps(gen_func)
        def wrapper(*args, **kwargs):
            gen = gen_func(*args, **kwargs)
            total = 0.0
            limit_triggered = False

            while True:
                try:
                    item = next(gen)
                except StopIteration as exc:
                    return exc.value if exc.value is not None else total

                print(item)
                amount = _parse_amount(item)
                if amount is not None:
                    total += amount
                    if not limit_triggered and total > limit:
                        limit_triggered = True
                        print("Shadow limit exceeded. Activating scheme.")

                yield item

        return wrapper

    return decorator


def suspicious_counter(threshold=150):
    def decorator(gen_func):
        @wraps(gen_func)
        def wrapper(*args, **kwargs):
            gen = gen_func(*args, **kwargs)
            excess_sum = 0.0

            while True:
                try:
                    item = next(gen)
                except StopIteration as exc:
                    return exc.value

                amount = _parse_amount(item)
                if amount is not None and amount > threshold:
                    excess_sum += amount - threshold
                    print(
                        f"Suspicious amount above {threshold}: {item} "
                        f"(accumulated excess: {excess_sum:.2f})"
                    )

                yield item

        return wrapper

    return decorator


@suspicious_counter(threshold=150)
@shadow(limit=200)
def transactions_stream():
    rows = [
        "payment 120",
        "broken_line",
        "refund 50",
        "transfer 300",
        "fee abc",
        "payment 90",
    ]
    total = 0.0
    for row in rows:
        yield row
        val = _parse_amount(row)
        if val is not None:
            total += val
    return total


def consume_generator(gen):
    while True:
        try:
            next(gen)
        except StopIteration as exc:
            return exc.value


if __name__ == "__main__":
    final_result = consume_generator(transactions_stream())
    print(f"Final sum: {final_result}")