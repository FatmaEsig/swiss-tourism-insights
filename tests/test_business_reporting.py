"""Vérifications des agrégations des indicateurs métier."""

import unittest

import pandas as pd

from src.business_reporting import build_regional_business_report


def _monthly_rows() -> list[dict[str, object]]:
    """Construit douze mois de test avec des valeurs faciles à vérifier."""
    rows = []
    for month in range(1, 13):
        nights = month * 100
        rows.append(
            {
                "Annee": 2024,
                "Mois_No": month,
                "Region_Code": 1,
                "Region_Nom": "Vaud",
                "Nuitees": nights,
                "Arrivees": month * 10,
                "Suisse_Nuitees": nights * 0.4,
                "Etranger_Nuitees": nights * 0.6,
                "Taux_occupation_chambres_pct": 40 + month,
                "Lits": 100 + month,
                "Chambres": 50 + month,
                "Etablissements": 10 + month,
            }
        )
    return rows


class RegionalBusinessReportTests(unittest.TestCase):
    def test_uses_monthly_regional_rows_only(self) -> None:
        rows = _monthly_rows()
        rows.extend(
            [
                {
                    **rows[0],
                    "Mois_No": 0,
                    "Nuitees": 1_000_000,
                },
                {
                    **rows[0],
                    "Mois_No": 1,
                    "Region_Code": 8100,
                    "Nuitees": 2_000_000,
                },
                {
                    **rows[0],
                    "Mois_No": 1,
                    "Region_Nom": "Suisse",
                    "Nuitees": 3_000_000,
                },
            ]
        )

        report = build_regional_business_report(pd.DataFrame(rows), "Vaud")

        self.assertEqual(report.nights, sum(month * 100 for month in range(1, 13)))
        self.assertEqual(report.strongest_month, 12)
        self.assertEqual(report.weakest_month, 1)
        self.assertEqual(report.low_months, (1, 2, 3, 4))
        self.assertAlmostEqual(report.low_months_share_pct or 0, 1000 / 7800 * 100)
        self.assertEqual(len(report.capacities), 3)

    def test_absent_and_empty_capacity_are_not_reported_as_zero(self) -> None:
        rows = _monthly_rows()[:1]
        rows[0].pop("Lits")
        rows[0]["Chambres"] = None
        rows[0]["Etablissements"] = None

        report = build_regional_business_report(pd.DataFrame(rows), "Vaud")

        self.assertEqual(report.capacities, ())
        self.assertEqual(
            report.unavailable_capacities,
            ("Lits", "Chambres", "Établissements"),
        )

    def test_all_missing_nights_remain_missing(self) -> None:
        rows = _monthly_rows()[:1]
        rows[0]["Nuitees"] = None
        rows[0]["Suisse_Nuitees"] = None
        rows[0]["Etranger_Nuitees"] = None

        report = build_regional_business_report(pd.DataFrame(rows), "Vaud")

        self.assertIsNone(report.nights)
        self.assertIsNone(report.strongest_month)
        self.assertIsNone(report.low_months_share_pct)


if __name__ == "__main__":
    unittest.main()
