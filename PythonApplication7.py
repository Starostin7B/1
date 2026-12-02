from __future__ import annotations

import random
import threading
import time
from dataclasses import dataclass, field


@dataclass
class RunStats:
    caught_count: int = 0
    lost_meds: int = 0
    stolen_by_warehouse: dict[str, int] = field(default_factory=dict)
    profit_by_warehouse: dict[str, float] = field(default_factory=dict)


class Warehouse:
    def __init__(
        self,
        name: str,
        meds: int,
        price_per_unit: float,
        use_lock: bool = True,
        race_delay: float = 0.0,
    ):
        self.name = name
        self.initial_meds = meds
        self.meds = meds
        self.price_per_unit = price_per_unit
        self.lock = threading.Lock()
        self.use_lock = use_lock
        self.race_delay = race_delay
        self.stolen_total = 0

    def _acquire_if_needed(self) -> None:
        if self.use_lock:
            self.lock.acquire()

    def _release_if_needed(self) -> None:
        if self.use_lock:
            self.lock.release()

    def steal(self, amount: int, runner_name: str, stats: RunStats) -> tuple[str, int, float]:
        """
        Attempt to steal `amount` units from this warehouse.
        Returns tuple: (outcome_status, stolen_amount, earned_profit).
        Possible statuses: 'caught', 'lost_meds', 'success', 'empty'.
        """
        self._acquire_if_needed()
        try:
            roll = random.random()

            if roll < 0.15:
                stats.caught_count += 1
                return ("caught", 0, 0.0)

            if roll < 0.30:
                lost = min(self.meds, random.randint(1, max(1, amount // 2)))
                if self.race_delay > 0:
                    time.sleep(self.race_delay)
                self.meds = max(0, self.meds - lost)
                stats.lost_meds += lost
                return ("lost_meds", 0, 0.0)

            if self.meds <= 0:
                return ("empty", 0, 0.0)
            available = min(self.meds, amount)
            if self.race_delay > 0:
                time.sleep(self.race_delay)

            actual_stolen = min(self.meds, available)
            if actual_stolen <= 0:
                return ("empty", 0, 0.0)

            new_meds = self.meds - actual_stolen
            if new_meds < 0:
                actual_stolen = max(0, self.meds)
                new_meds = 0

            self.meds = new_meds
            self.stolen_total += actual_stolen
            earned = actual_stolen * self.price_per_unit

            stats.stolen_by_warehouse[self.name] = (
                stats.stolen_by_warehouse.get(self.name, 0) + actual_stolen
            )
            stats.profit_by_warehouse[self.name] = (
                stats.profit_by_warehouse.get(self.name, 0.0) + earned
            )
            return ("success", actual_stolen, earned)
        finally:
            self._release_if_needed()


class Runner(threading.Thread):
    def __init__(
        self,
        name: str,
        warehouses: list[Warehouse],
        stats: RunStats,
        attempts: int = 10,
        min_sleep: float = 0.01,
        max_sleep: float = 0.03,
        progress_index: int = 0,
        progress_bars: list[str] | None = None,
        progress_lock: threading.Lock | None = None,
        show_progress: bool = False,
    ):
        super().__init__(name=name)
        self.warehouses = warehouses
        self.stats = stats
        self.attempts = attempts
        self.min_sleep = min_sleep
        self.max_sleep = max_sleep
        self.progress_index = progress_index
        self.progress_bars = progress_bars
        self.progress_lock = progress_lock
        self.show_progress = show_progress

    def _update_progress(self, step: int) -> None:
        if not self.show_progress or self.progress_bars is None or self.progress_lock is None:
            return
        pct = int((step / self.attempts) * 20)
        bar = "#" * pct + "-" * (20 - pct)
        with self.progress_lock:
            self.progress_bars[self.progress_index] = f"{self.name}: [{bar}] {step}/{self.attempts}"

    def run(self) -> None:
        self._update_progress(0)
        for step in range(1, self.attempts + 1):
            wh = random.choice(self.warehouses)
            amount = random.randint(10, 30)
            wh.steal(amount, self.name, self.stats)
            self._update_progress(step)
            if step < self.attempts:
                time.sleep(random.uniform(self.min_sleep, self.max_sleep))


def check_invariants(warehouses: list[Warehouse], stats: RunStats) -> tuple[bool, str]:

    for wh in warehouses:
        if wh.meds < 0:
            return False, (
                f"Invariant 1 broken on '{wh.name}': meds={wh.meds} < 0"
            )

    for wh in warehouses:
        recorded_stolen = stats.stolen_by_warehouse.get(wh.name, 0)
        if wh.stolen_total != recorded_stolen:
            return False, (
                f"Invariant 2a broken on '{wh.name}': wh.stolen_total={wh.stolen_total} "
                f"!= stats.stolen={recorded_stolen}"
            )
        if wh.initial_meds != wh.meds + wh.stolen_total:
            return False, (
                f"Invariant 2b broken on '{wh.name}': initial={wh.initial_meds} "
                f"!= remaining({wh.meds}) + stolen({wh.stolen_total})"
            )

    expected_total_profit = sum(
        stats.stolen_by_warehouse.get(wh.name, 0) * wh.price_per_unit for wh in warehouses
    )
    actual_total_profit = sum(stats.profit_by_warehouse.values())
    if abs(actual_total_profit - expected_total_profit) > 1e-6:
        return False, (
            f"Invariant 3 broken: actual_profit={actual_total_profit:.4f} "
            f"!= expected_profit={expected_total_profit:.4f}"
        )

    return True, "OK"


def run_single_simulation(
    num_warehouses: int = 4,
    num_runners: int = 5,
    attempts_per_runner: int = 10,
    use_lock: bool = True,
    race_delay: float = 0.0,
    show_progress: bool = False,
    min_sleep: float = 0.01,
    max_sleep: float = 0.03,
) -> tuple[list[Warehouse], RunStats]:
    warehouses = [
        Warehouse(
            name=f"WH-{i + 1}",
            meds=random.randint(100, 300),
            price_per_unit=round(random.uniform(5.0, 25.0), 2),
            use_lock=use_lock,
            race_delay=race_delay,
        )
        for i in range(num_warehouses)
    ]
    stats = RunStats()
    progress_bars = ["" for _ in range(num_runners)]
    progress_lock = threading.Lock()

    runners = [
        Runner(
            name=f"Runner-{i + 1}",
            warehouses=warehouses,
            stats=stats,
            attempts=attempts_per_runner,
            min_sleep=min_sleep,
            max_sleep=max_sleep,
            progress_index=i,
            progress_bars=progress_bars,
            progress_lock=progress_lock,
            show_progress=show_progress,
        )
        for i in range(num_runners)
    ]

    for r in runners:
        r.start()

    if show_progress:
        while any(r.is_alive() for r in runners):
            with progress_lock:
                snapshot = " | ".join(progress_bars)
            print(f"\r{snapshot}", end="", flush=True)
            time.sleep(0.05)
        with progress_lock:
            snapshot = " | ".join(progress_bars)
        print(f"\r{snapshot}")

    for r in runners:
        r.join()

    return warehouses, stats


def print_report(run_id: int, warehouses: list[Warehouse], stats: RunStats) -> None:
    total_profit = sum(stats.profit_by_warehouse.values())
    total_stolen = sum(stats.stolen_by_warehouse.values())
    print(f"--- Run #{run_id} Report ---")
    for wh in warehouses:
        stolen = stats.stolen_by_warehouse.get(wh.name, 0)
        wh_profit = stats.profit_by_warehouse.get(wh.name, 0.0)
        print(
            f"  {wh.name}: initial={wh.initial_meds}, remaining={wh.meds}, "
            f"stolen={stolen}, rate={wh.price_per_unit:.2f}, profit={wh_profit:.2f}"
        )
    print(
        f"  Total stolen: {total_stolen} | Total profit: {total_profit:.2f} | "
        f"Caught: {stats.caught_count} | Lost meds: {stats.lost_meds}"
    )


if __name__ == "__main__":
    print("=== 1. Detailed sample runs with progress bars (with lock) ===")
    for sample_run in range(1, 4):
        whs, st = run_single_simulation(
            num_warehouses=4,
            num_runners=5,
            attempts_per_runner=10,
            use_lock=True,
            race_delay=0.0,
            show_progress=True,
            min_sleep=0.02,
            max_sleep=0.06,
        )
        ok, msg = check_invariants(whs, st)
        assert ok, msg
        print_report(sample_run, whs, st)

    print("\n=== 2. 100 runs invariant check (with lock) ===")
    total_profits_100 = []
    for run_num in range(1, 101):
        whs, st = run_single_simulation(
            num_warehouses=4,
            num_runners=5,
            attempts_per_runner=10,
            use_lock=True,
            race_delay=0.0,
            show_progress=False,
            min_sleep=0.001,
            max_sleep=0.005,
        )
        ok, msg = check_invariants(whs, st)
        assert ok, f"Run #{run_num} failed: {msg}"
        total_profits_100.append(sum(st.profit_by_warehouse.values()))

    avg_profit = sum(total_profits_100) / len(total_profits_100)
    print(f"All 100 runs passed invariants! Average profit per run: {avg_profit:.2f}")

    print("\n=== 3. Race condition test: use_lock=False + time.sleep(0.001) ===")
    broken_run = None
    for run_num in range(1, 101):
        whs, st = run_single_simulation(
            num_warehouses=2,
            num_runners=8,
            attempts_per_runner=10,
            use_lock=False,
            race_delay=0.001,
            show_progress=False,
            min_sleep=0.001,
            max_sleep=0.003,
        )
        ok, msg = check_invariants(whs, st)
        if not ok:
            broken_run = (run_num, msg, whs, st)
            break

    if broken_run:
        r_num, r_msg, r_whs, r_st = broken_run
        print(f"Broke on run #{r_num}: {r_msg}")
        print_report(r_num, r_whs, r_st)
    else:
        print("No invariant broke in 100 runs (try increasing num_runners or race_delay).")