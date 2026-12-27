"""Run manually with bench Python. No site writes or customer data."""

from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from commerce_studio_360.importers.tabular import analyze_tabular


def benchmark():
	with TemporaryDirectory() as folder:
		path = Path(folder) / "sample.csv"
		for count in (100, 500, 1000):
			path.write_text(
				"external_order_id,external_sku,qty\n"
				+ "".join(f"R{i},SKU1,1\nR{i},SKU2,2\n" for i in range(count))
			)
			times = []
			for _ in range(5):
				start = perf_counter()
				orders = analyze_tabular(path)["orders"]
				times.append(perf_counter() - start)
				assert len(orders) == count
				assert all(len(o["items"]) == 2 and o["quantity_total"] == 3 for o in orders)
			print(count, "orders, median ms", round(median(times) * 1000, 2))


if __name__ == "__main__":
	benchmark()
