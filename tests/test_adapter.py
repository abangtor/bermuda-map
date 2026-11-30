"""Tiny synthetic source-contract checks; no HA install or private captured data."""

import importlib
import sys
import unittest
from pathlib import Path
from types import ModuleType
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
# Import pure modules without executing the HA integration's __init__.
package = ModuleType("bermuda_map")
package.__path__ = [str(ROOT / "custom_components/bermuda_map")]
sys.modules.setdefault("bermuda_map", package)
a = importlib.import_module("bermuda_map.bermuda_adapter")


def advert(stamp=99, rssi=-65, source="rotating-a", scanner="scanner-a"):
    return NS(stamp=stamp, rssi=rssi, device_address=source, scanner_address=scanner)


def coordinator(*adverts):
    return NS(
        devices={
            "beacon-a": NS(
                unique_id="logical-a",
                is_scanner=False,
                adverts={str(i): ad for i, ad in enumerate(adverts)},
            )
        },
        async_add_listener=lambda fn: lambda: None,
    )


class AdapterTests(unittest.TestCase):
    def test_copies_without_distance_entities(self):
        obs = a.snapshot(coordinator(advert()), now=100).observations[0]
        self.assertEqual((obs.target_id, obs.rssi, obs.age), ("logical-a", -65, 1))

    def test_rotating_addresses_deduplicate(self):
        result = a.snapshot(
            coordinator(advert(98), advert(99, source="rotating-b")), now=100
        )
        self.assertEqual(len(result.observations), 1)
        self.assertEqual(result.observations[0].source_id, "rotating-b")

    def test_stale_invalid_and_future_rejected(self):
        result = a.snapshot(
            coordinator(
                advert(20), advert(rssi=float("nan")), advert(rssi=-127), advert(500)
            ),
            now=100,
        )
        self.assertFalse(result.observations)

    def test_target_filter(self):
        self.assertFalse(
            a.snapshot(
                coordinator(advert()), now=100, targets=frozenset({"other"})
            ).observations
        )

    def test_changed_contract_fails_closed(self):
        with self.assertRaises(a.UnsupportedSource):
            a.snapshot(NS(devices=[]), now=100)


if __name__ == "__main__":
    unittest.main()
