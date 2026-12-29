import unittest

from src.quota_guard import calculate_charge_nano


class QuotaGuardPublicTests(unittest.TestCase):
    def test_exact_integer_rounding_for_non_gib_memory(self) -> None:
        # 256 MiB -> 256/1024 = 0.25 GiB -> 750 nano-USD/s.
        # 333 MiB -> (333 * 3000 + 512) // 1024 = 976 nano-USD/s (int float truncates to 975).
        got = calculate_charge_nano(
            status="deleted",
            vcpu=1,
            mem_mib=333,
            disk_gib=1,
            exec_seconds=10,
            export_seconds=0,
        )
        expected = (11_000 + 976 + 250) * 10
        self.assertEqual(got, expected)

    def test_pilot_profile_active_execution(self) -> None:
        got = calculate_charge_nano(
            status="deleted",
            vcpu=2,
            mem_mib=4096,
            disk_gib=16,
            exec_seconds=1,
            export_seconds=0,
        )
        # 2*11000 + 4*3000 + 16*250 = 22000 + 12000 + 4000 = 38000 nano-USD ($0.000038/s)
        self.assertEqual(got, 38_000)


if __name__ == "__main__":
    unittest.main()
